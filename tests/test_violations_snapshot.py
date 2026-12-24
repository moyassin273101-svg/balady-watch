"""Balady violations: the snapshot robot route (docs/rpa/SNAPSHOT_CONTRACT.md), its faults,
alerts, scope and tenancy. Fake data only; national-ID-looking values are invented."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Alert, Asset, AuditLog, Branch, Tenant, Violation
from app.services import audit
from app.services import robot_clients as clients
from app.services.checks import _already_alerted
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now
from tests.conftest import auth

ACTION = "balady_violations"
TODAY = riyadh_today()


def iso(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


@pytest.fixture
def licensed(session: Session, branch: Branch) -> Asset:
    asset = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-100",
                  expiry_date=date(2999, 1, 1))
    session.add(asset)
    session.commit()
    return asset


@pytest.fixture
def token(session: Session, licensed: Asset) -> str:
    issued = clients.create(session, T, audit.CLI, key="violations_daily",
                            display_name_ar="روبوت المخالفات", actions=[ACTION])
    session.commit()
    return issued.token


def item(no: str = "V-1", **over: object) -> dict:
    base = {"violation_no": no, "description": "عدم تجديد اللوحة", "detected_on": iso(-3),
            "license_no": "B-100", "municipality": "بلدية", "regulation_item": "3/2",
            "repeat_count": 1, "units": 1, "objection_deadline": iso(27), "status": "open",
            "fine_amount": "1500.00", "invoice_status": "unpaid", "details_read": True}
    return base | over


def send(client: TestClient, token: str, items: list[dict], run: str = "run-1") -> list[dict]:
    r = client.post(f"/api/v1/rpa/batch/{ACTION}/snapshot",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"contract_version": "1", "run_key": run, "items": items})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def verdicts(out: list[dict]) -> list[str]:
    return [v["verdict"] for v in out]


def row(session: Session, no: str = "V-1") -> Violation:
    session.expire_all()
    return session.query(Violation).filter_by(violation_no=no).one()


def alerts(session: Session) -> list[tuple[str, str | None]]:
    session.expire_all()
    return [(a.kind, a.topic) for a in session.query(Alert).order_by(Alert.id)]


def second_run(client: TestClient, token: str) -> None:
    send(client, token, [item("V-0")], run="first")           # the first import


# --- happy path, repeat, idempotency ---------------------------------------------------


def test_a_new_violation_is_stored_linked_and_repeats_are_unchanged(
        api_client: TestClient, session: Session, token: str, licensed: Asset) -> None:
    second_run(api_client, token)
    assert verdicts(send(api_client, token, [item()])) == ["created"]
    v = row(session)
    assert v.asset_id == licensed.id and v.branch_id == licensed.branch_id
    assert str(v.fine_amount) == "1500.00" and not v.needs_review
    assert verdicts(send(api_client, token, [item()])) == ["unchanged"]
    assert verdicts(send(api_client, token, [item(status="closed")])) == ["updated"]
    assert ("violation", "new") in alerts(session)
    assert alerts(session).count(("violation", "new")) == 1          # once, whatever repeats
    actions = [a.action for a in session.query(AuditLog)]
    assert actions.count("violation.snapshot") == 3          # created, unchanged: none, updated


def test_the_first_import_sends_one_summary_and_only_close_deadlines(
        api_client: TestClient, session: Session, token: str) -> None:
    send(api_client, token, [item("V-1"), item("V-2", objection_deadline=iso(3)),
                             item("V-3", license_no="NOPE-1")], run="day-1")
    send(api_client, token, [item("V-4", details_read=False)], run="day-1")   # a 2nd page
    got = alerts(session)
    assert got.count(("violations_summary", None)) == 1
    assert ("violation", "deadline") in got and ("violation", "new") not in got
    assert ("violation", "review") not in got
    summary = session.query(Alert).filter_by(kind="violations_summary").one()
    assert "4 مخالفة" in summary.message and "1 غير مربوطة" in summary.message


def test_an_unlinked_violation_alerts_from_the_second_run(
        api_client: TestClient, session: Session, token: str) -> None:
    second_run(api_client, token)
    send(api_client, token, [item("V-9", license_no="NOT-OURS")])
    a = session.query(Alert).filter_by(topic="new").one()
    assert a.asset_id is None and a.violation_id == row(session, "V-9").id


def test_duplicates_in_one_call_and_more_than_100_items(
        api_client: TestClient, session: Session, token: str) -> None:
    assert verdicts(send(api_client, token, [item(), item()])) == ["created", "duplicate"]
    r = api_client.post(f"/api/v1/rpa/batch/{ACTION}/snapshot",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"contract_version": "1", "run_key": "x",
                              "items": [item(f"V-{i}") for i in range(101)]})
    assert r.status_code == 422


# --- faults: never guess ----------------------------------------------------------------


@pytest.mark.parametrize(("over", "reason", "missing"), [
    ({"fine_amount": "2026-12-20"}, "shifted_columns", "fine_amount"),
    ({"fine_amount": "abc"}, "fine_unreadable", "fine_amount"),
    ({"detected_on": "20/12/2026"}, "date_format", "detected_on"),
    ({"objection_deadline": iso(-10)}, "dates_inconsistent", "objection_deadline"),
    ({"details_read": False}, "details_unread", "description"),
    ({"status": "مفتوحة"}, "status_unknown", "status"),
])
def test_a_fault_is_stored_for_review_without_the_bad_value(
        api_client: TestClient, session: Session, token: str, over: dict, reason: str,
        missing: str) -> None:
    out = send(api_client, token, [item(**over)])
    assert verdicts(out) == ["needs_review"] and reason in out[0]["detail"]
    v = row(session)
    assert v.needs_review and reason in v.review_reason and getattr(v, missing) is None


def test_a_fault_never_overwrites_a_good_value(api_client: TestClient, session: Session,
                                               token: str) -> None:
    send(api_client, token, [item()])
    send(api_client, token, [item(fine_amount="2026-12-01", objection_deadline=iso(-40))],
         run="run-2")
    v = row(session)
    assert str(v.fine_amount) == "1500.00" and v.objection_deadline.isoformat() == iso(27)
    assert v.needs_review
    send(api_client, token, [item()], run="run-3")          # a clean reading clears the mark
    assert not row(session).needs_review


def test_a_national_id_in_the_license_field_is_never_stored_or_logged(
        api_client: TestClient, session: Session, token: str,
        caplog: pytest.LogCaptureFixture) -> None:
    fake_id = "1" + "0" * 8 + "7"
    out = send(api_client, token, [item(license_no=fake_id)])
    assert verdicts(out) == ["needs_review"] and "license_is_national_id" in out[0]["detail"]
    v = row(session)
    assert v.license_no is None and v.asset_id is None
    assert fake_id not in caplog.text and fake_id not in str(out)
    assert all(fake_id not in str(a.after) for a in session.query(AuditLog))


def test_a_deadline_needing_review_alerts_review_not_deadline(
        api_client: TestClient, session: Session, token: str) -> None:
    second_run(api_client, token)
    send(api_client, token, [item(objection_deadline=iso(2), fine_amount="2026-01-01")])
    got = alerts(session)
    assert ("violation", "review") in got and ("violation", "deadline") not in got


def test_one_bad_item_does_not_drop_the_others(api_client: TestClient, session: Session,
                                               token: str) -> None:
    out = send(api_client, token, [item("bad number!"), item("V-2"),
                                   item("V-3", description="x" * 2001)])
    assert verdicts(out) == ["invalid", "created", "invalid"]


# --- alerts and the daily check ---------------------------------------------------------


def test_a_violation_alert_does_not_hide_the_same_days_expiry_alert(
        session: Session, licensed: Asset) -> None:
    v = Violation(tenant_id=T, violation_no="V-X", asset_id=licensed.id, needs_review=False,
                  first_seen_at=datetime(2026, 12, 24), last_seen_at=datetime(2026, 12, 24))
    session.add(v)
    session.flush()
    session.add(Alert(tenant_id=T, kind="violation", asset_id=licensed.id, violation_id=v.id,
                      topic="new", level="warn", message="x", created_at=utc_now()))
    session.commit()
    assert not _already_alerted(session, T, licensed.id, "warn", TODAY)


# --- authentication, tenancy, scope -----------------------------------------------------


def test_bad_token_wrong_action_and_wrong_route(api_client: TestClient, session: Session,
                                                token: str) -> None:
    url = f"/api/v1/rpa/batch/{ACTION}/snapshot"
    body = {"contract_version": "1", "run_key": "r", "items": [item()]}
    assert api_client.post(url, json=body).status_code == 401
    other = clients.create(session, T, audit.CLI, key="masar", display_name_ar="مسار",
                           actions=["masar_open_request"])
    session.commit()
    assert api_client.post(url, json=body, headers={
        "Authorization": f"Bearer {other.token}"}).status_code == 403
    assert api_client.post(f"/api/v1/rpa/batch/{ACTION}/work", json={}, headers={
        "Authorization": f"Bearer {token}"}).status_code == 404
    assert api_client.post(url, json=body | {"contract_version": "9"}, headers={
        "Authorization": f"Bearer {token}"}).status_code == 409


def test_the_tenant_is_the_tokens(api_client: TestClient, session: Session, token: str) -> None:
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.commit()
    theirs = clients.create(session, "other-co", audit.CLI, key="their_robot", display_name_ar="روبوت",
                            actions=[ACTION])
    session.commit()
    send(api_client, theirs.token, [item("V-1")])
    v = row(session)
    assert v.tenant_id == "other-co" and v.asset_id is None     # never linked to our license


def test_the_list_follows_scope_and_hides_unlinked_from_branch_users(
        api_client: TestClient, session: Session, token: str, grant, branch: Branch) -> None:  # noqa: ANN001
    send(api_client, token, [item("V-1"), item("V-2", license_no="NOT-OURS")])
    grant("admin@v.test", "admin")
    grant("officer@v.test", "branch_officer", "branch", branch.code)
    r = api_client.get("/api/v1/violations", headers=auth("admin@v.test"))
    assert r.status_code == 200 and r.headers["X-Total-Count"] == "2"
    r = api_client.get("/api/v1/violations", headers=auth("officer@v.test"))
    assert [v["violation_no"] for v in r.json()] == ["V-1"]
    s = api_client.get("/api/v1/violations/summary", headers=auth("officer@v.test")).json()
    assert s["unlinked"] == 0 and s["open"] == 1
    s = api_client.get("/api/v1/violations/summary", headers=auth("admin@v.test")).json()
    assert s["unlinked"] == 1 and s["open"] == 2 and s["open_fines_total"] in ("3000.00", "3000")
    assert api_client.get("/api/v1/violations").status_code == 401


def test_another_tenants_violations_are_never_listed(
        api_client: TestClient, session: Session, grant) -> None:  # noqa: ANN001
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.add(Violation(tenant_id="other-co", violation_no="THEIRS", needs_review=False,
                          first_seen_at=datetime(2026, 12, 1), last_seen_at=datetime(2026, 12, 1)))
    session.commit()
    grant("admin@v.test", "admin")
    r = api_client.get("/api/v1/violations", headers=auth("admin@v.test"))
    assert r.json() == [] and r.headers["X-Total-Count"] == "0"


# --- review round 1 ----------------------------------------------------------------------


def test_a_national_id_in_arabic_indic_digits_is_never_stored(
        api_client: TestClient, session: Session, token: str) -> None:
    fake_id = "١" + "٠" * 8 + "٧"
    out = send(api_client, token, [item(license_no=fake_id)])
    assert "license_is_national_id" in out[0]["detail"] and row(session).license_no is None


def test_a_non_text_number_is_one_invalid_item(api_client: TestClient, session: Session,
                                               token: str) -> None:
    out = send(api_client, token, [item(violation_no=["x"]), item(violation_no={"a": 1}),
                                   item("V-2")])
    assert verdicts(out) == ["invalid", "invalid", "created"]


def test_the_link_follows_the_trusted_license_number(
        api_client: TestClient, session: Session, token: str, licensed: Asset,
        branch: Branch) -> None:
    send(api_client, token, [item(license_no="NOT-YET")])
    assert row(session).asset_id is None
    later = Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense", number="NOT-YET",
                  expiry_date=date(2999, 1, 1))
    session.add(later)
    session.commit()
    assert verdicts(send(api_client, token, [item(license_no="NOT-YET")], run="r2")) == [
        "updated"]                                       # linked now: a change, not unchanged
    assert row(session).asset_id == later.id
    send(api_client, token, [item()], run="r3")          # the number moved to B-100
    assert row(session).asset_id == licensed.id


# --- review round 2 ----------------------------------------------------------------------


def test_a_new_detection_date_against_the_stored_deadline_is_a_fault(
        api_client: TestClient, session: Session, token: str) -> None:
    send(api_client, token, [item()])                      # deadline in 27 days
    later = dict(item(detected_on=iso(-1)))
    later.pop("objection_deadline")
    send(api_client, token, [later | {"detected_on": iso(0)}], run="r2")
    v = row(session)
    assert v.detected_on.isoformat() == iso(0) and not v.needs_review      # agrees: stored
    bad = dict(item())
    bad.pop("objection_deadline")
    bad["detected_on"] = (TODAY + timedelta(days=1)).isoformat()
    session.query(Violation).update({"objection_deadline": TODAY - timedelta(days=1)})
    session.commit()
    out = send(api_client, token, [bad], run="r3")
    assert "dates_inconsistent" in out[0]["detail"]
    assert row(session).detected_on.isoformat() == iso(0)                  # not overwritten


def test_a_number_with_a_trailing_newline_is_invalid(api_client: TestClient,
                                                     token: str) -> None:
    assert verdicts(send(api_client, token, [item("V-1\n")])) == ["invalid"]


def test_several_licenses_with_the_number_link_none(
        api_client: TestClient, session: Session, token: str, branch: Branch) -> None:
    session.add(Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense", number="B-100",
                      expiry_date=date(2999, 1, 1)))
    session.commit()
    send(api_client, token, [item()])
    assert row(session).asset_id is None


def test_an_empty_first_run_counts_so_the_next_run_alerts(
        api_client: TestClient, session: Session, token: str) -> None:
    assert send(api_client, token, [], run="empty") == []
    send(api_client, token, [item()], run="next")
    assert ("violation", "new") in alerts(session)


# --- review round 3 ----------------------------------------------------------------------


def test_a_non_object_item_is_one_invalid_verdict(api_client: TestClient, token: str) -> None:
    assert verdicts(send(api_client, token, [None, 5, item("V-2")])) == [
        "invalid", "invalid", "created"]


def test_the_merged_dates_are_checked_too(api_client: TestClient, session: Session,
                                          token: str) -> None:
    first = item()
    first.pop("objection_deadline")
    send(api_client, token, [first | {"detected_on": iso(-30)}])
    faulty = item(detected_on=iso(-2), objection_deadline=iso(80), details_read=False)
    out = send(api_client, token, [faulty], run="r2")
    assert "dates_inconsistent" in out[0]["detail"]
    v = row(session)
    assert v.detected_on.isoformat() == iso(-30) and v.objection_deadline is None


def test_a_transferred_license_takes_its_violations_to_the_new_branch(
        session: Session, licensed: Asset, branch: Branch, grant) -> None:  # noqa: ANN001
    from app.services.access import load_principal
    from app.services.closure_decision import _transfer
    admin = load_principal(session, grant("admin@v.test", "admin").user)
    other = Branch(tenant_id=T, code="OTH-1", name="فرع آخر", region_id=branch.region_id,
                   company_id=branch.company_id)
    session.add(other)
    session.flush()
    session.add(Violation(tenant_id=T, violation_no="V-T", asset_id=licensed.id,
                          branch_id=branch.id, needs_review=False,
                          first_seen_at=utc_now(), last_seen_at=utc_now()))
    session.commit()
    _transfer(session, admin, licensed, other.id, audit.CLI)
    session.commit()
    assert row(session, "V-T").branch_id == other.id
