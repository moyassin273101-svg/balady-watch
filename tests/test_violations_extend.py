"""Balady violations, the extended snapshot (SNAPSHOT_CONTRACT.md §3, owner 2026-12-31): the
invoice number, establishment, license type, notes and raw status; the CR number; no
national ID in the free text; the
`unpaid_fine` and `repeat` alerts. Fake data only; ID-looking values are invented."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Alert, Asset, AuditLog, Branch, Tenant, Violation
from app.services import audit
from app.services import robot_clients as clients
from app.services.violation_alerts import money_state
from app.violation_rules import repeated, unpaid_fine
from tests.conftest import auth

from .test_violations_snapshot import (  # noqa: F401 - fixtures
    ACTION,
    alerts,
    item,
    licensed,
    row,
    second_run,
    send,
    token,
    verdicts,
)

DETAILS = {"invoice_no": "INV-2026-0042", "establishment_name": "مؤسسة تجريبية",
           "license_type": "رخصة تجارية", "notes": "ملاحظة المراقب", "raw_status": "معتمدة - مقبولة"}
CR = "7" + "0" * 9                      # invented
FAKE_ID = "1" + "0" * 8 + "7"           # invented, shaped like a national ID
ARABIC = str.maketrans("0123456789", "".join(chr(0x0660 + n) for n in range(10)))
PAID = {"invoice_status": "paid"}


def topics(session: Session) -> list[str | None]:
    return [topic for _kind, topic in alerts(session)]


def test_the_new_fields_are_stored_listed_and_a_repeat_changes_nothing(
        api_client: TestClient, session: Session, token: str, grant) -> None:  # noqa: ANN001, F811
    assert verdicts(send(api_client, token, [item(**DETAILS)])) == ["created"]
    v = row(session)
    assert {name: getattr(v, name) for name in DETAILS} == DETAILS
    before = session.query(AuditLog).count(), session.query(Alert).count()
    assert verdicts(send(api_client, token, [item(**DETAILS)])) == ["unchanged"]
    assert (session.query(AuditLog).count(), session.query(Alert).count()) == before
    assert verdicts(send(api_client, token, [item(**DETAILS | {"notes": "أخرى"})])) == ["updated"]
    grant("admin@v.test", "admin")
    listed = api_client.get("/api/v1/violations", headers=auth("admin@v.test")).json()[0]
    assert {name: listed[name] for name in DETAILS} == DETAILS | {"notes": "أخرى"}


def test_an_item_without_the_new_fields_is_accepted_and_keeps_stored_ones(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    send(api_client, token, [item(**DETAILS)])
    assert verdicts(send(api_client, token, [item()])) == ["unchanged"]    # an older robot
    assert row(session).invoice_no == DETAILS["invoice_no"]


@pytest.mark.parametrize("name", ["invoice_no", "establishment_name", "notes", "raw_status",
                                  "license_type"])
def test_a_value_shaped_like_a_national_id_is_never_stored_or_logged(
        api_client: TestClient, session: Session, token: str, name: str,  # noqa: F811
        caplog: pytest.LogCaptureFixture) -> None:
    out = send(api_client, token, [item(**{name: FAKE_ID})])
    assert verdicts(out) == ["needs_review"] and "value_is_national_id" in out[0]["detail"]
    assert getattr(row(session), name) is None
    assert FAKE_ID not in caplog.text and FAKE_ID not in str(out)
    assert all(FAKE_ID not in str(a.after) for a in session.query(AuditLog))


@pytest.mark.parametrize("written", [FAKE_ID, *(
    FAKE_ID.translate(str.maketrans("0123456789", "".join(chr(zero + n) for n in range(10))))
    for zero in (0x0660, 0x06F0, 0xFF10))])        # Arabic-Indic, Persian, fullwidth
def test_a_national_id_inside_the_notes_is_never_stored(
        api_client: TestClient, session: Session, token: str, written: str) -> None:  # noqa: F811
    out = send(api_client, token, [item(notes=f"صاحب المنشأة ({written}) لم يحضر")])
    assert verdicts(out) == ["needs_review"] and "value_is_national_id" in out[0]["detail"]
    assert row(session).notes is None and written not in str(out)


def test_a_longer_number_inside_a_text_is_not_an_id(api_client: TestClient, session: Session,
                                                    token: str) -> None:  # noqa: F811
    text = "رقم الفاتورة 123456789012"
    assert verdicts(send(api_client, token, [item(notes=text)])) == ["created"]
    assert row(session).notes == text


def test_a_new_field_over_its_limit_is_one_invalid_item(api_client: TestClient,
                                                        token: str) -> None:  # noqa: F811
    out = send(api_client, token, [item("V-1", invoice_no="9" * 65), item("V-2")])
    assert verdicts(out) == ["invalid", "created"]


# --- the Commercial Register number, on the violation --------------------------------------


def test_each_violation_keeps_its_own_cr(api_client: TestClient, session: Session,
                                         token: str, grant) -> None:  # noqa: ANN001, F811
    other = "4" + "0" * 9           # the company has several registers
    send(api_client, token, [item("V-1", cr_number=CR), item("V-2", cr_number=other),
                             item("V-3", license_no="NOT-OURS", cr_number=CR)])
    assert [row(session, f"V-{n}").cr_number for n in (1, 2, 3)] == [CR, other, CR]
    assert row(session, "V-3").branch_id is None
    assert verdicts(send(api_client, token, [item("V-1")])) == ["unchanged"]    # not sent: kept
    grant("admin@v.test", "admin")
    listed = api_client.get("/api/v1/violations", headers=auth("admin@v.test")).json()
    assert {v["violation_no"]: v["cr_number"] for v in listed}["V-2"] == other


def test_the_cr_of_an_item_with_a_fault_is_not_trusted(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    out = send(api_client, token, [item(cr_number=CR, fine_amount="2026-12-01")])
    assert "shifted_columns" in out[0]["detail"]
    assert row(session).cr_number is None


@pytest.mark.parametrize("bad", ["CR-12", "7" * 40, 7000000000])
def test_a_cr_that_is_not_ten_digits_is_a_fault_not_an_invalid_item(
        api_client: TestClient, session: Session, token: str, bad: object) -> None:  # noqa: F811
    out = send(api_client, token, [item(cr_number=bad)])
    assert verdicts(out) == ["needs_review"] and "cr_unreadable" in out[0]["detail"]
    assert row(session).cr_number is None


# --- a national ID in the portal's free text ------------------------------------------------


@pytest.mark.parametrize("name", ["description", "municipality", "regulation_item"])
@pytest.mark.parametrize("written", [FAKE_ID, FAKE_ID.translate(ARABIC)])
def test_a_national_id_in_the_free_text_is_never_stored(
        api_client: TestClient, session: Session, token: str, name: str,  # noqa: F811
        written: str, caplog: pytest.LogCaptureFixture) -> None:
    out = send(api_client, token, [item(**{name: f"المخالف {written} في الموقع"})])
    assert verdicts(out) == ["needs_review"] and "value_is_national_id" in out[0]["detail"]
    assert getattr(row(session), name) is None
    assert written not in caplog.text and written not in str(out)
    assert all(written not in str(a.after) for a in session.query(AuditLog))
    assert all(written not in a.message for a in session.query(Alert))


def test_an_id_stored_before_the_rule_goes_with_the_next_reading(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    send(api_client, token, [item()])
    row(session).description = f"المخالف {FAKE_ID}"
    session.commit()
    send(api_client, token, [item(description=f"المخالف {FAKE_ID}")])
    assert row(session).description is None


def test_a_number_in_arabic_digits_is_a_valid_regulation_item(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    assert verdicts(send(api_client, token, [item(regulation_item="١٢")])) == ["created"]
    assert row(session).regulation_item == "١٢"


def test_an_empty_row_is_neither_unpaid_nor_repeated() -> None:
    assert not unpaid_fine(None, None) and not repeated(None)
    assert not unpaid_fine("unpaid", None)
    assert money_state(Violation()) == (False, False)


# --- alerts: unpaid_fine, repeat ---------------------------------------------------------


@pytest.mark.parametrize(("over", "fires"), [
    ({"invoice_status": "unpaid", "fine_amount": "1500.00"}, True),
    ({"invoice_status": "unpaid", "fine_amount": "0.00"}, False),
    ({"invoice_status": "unpaid", "fine_amount": None}, False),
    ({"invoice_status": "paid", "fine_amount": "1500.00"}, False),
    ({"invoice_status": "none", "fine_amount": "1500.00"}, False),
    ({"invoice_status": None, "fine_amount": "1500.00"}, False),
])
def test_unpaid_fine_fires_only_on_an_unpaid_invoice_with_a_fine(
        api_client: TestClient, session: Session, token: str, over: dict,  # noqa: F811
        fires: bool) -> None:
    second_run(api_client, token)
    send(api_client, token, [item(**over)])
    assert ("unpaid_fine" in topics(session)) is fires


def test_unpaid_fine_fires_once_when_a_paid_violation_becomes_unpaid(
        api_client: TestClient, session: Session, token: str, licensed: Asset) -> None:  # noqa: F811
    second_run(api_client, token)
    send(api_client, token, [item(**PAID)])
    assert "unpaid_fine" not in topics(session)
    send(api_client, token, [item()])
    send(api_client, token, [item()])                   # the same page again
    send(api_client, token, [item(notes="تحديث")])      # another change, still unpaid
    alert = session.query(Alert).filter_by(topic="unpaid_fine").one()
    assert (alert.level, alert.kind, alert.asset_id) == ("warn", "violation", licensed.id)
    assert "1500.00" in alert.message and alert.violation_id == row(session).id


@pytest.mark.parametrize(("count", "fires"), [(None, False), (0, False), (1, False),
                                              (2, True), (5, True)])
def test_repeat_fires_from_two_at_the_escalation_level(
        api_client: TestClient, session: Session, token: str, count: int | None,  # noqa: F811
        fires: bool) -> None:
    second_run(api_client, token)
    send(api_client, token, [item(repeat_count=count, **PAID)])
    found = session.query(Alert).filter_by(topic="repeat").all()
    assert len(found) == (1 if fires else 0)
    assert all(a.level == "escalate" and str(count) in a.message for a in found)


def test_repeat_fires_once_when_the_count_reaches_two(api_client: TestClient, session: Session,
                                                      token: str) -> None:  # noqa: F811
    second_run(api_client, token)
    send(api_client, token, [item(**PAID)])
    send(api_client, token, [item(repeat_count=2, **PAID)])
    send(api_client, token, [item(repeat_count=3, **PAID)])
    assert topics(session).count("repeat") == 1
    assert {"new", "repeat"} <= set(topics(session))       # the earlier alerts are kept


def test_the_first_import_counts_them_in_its_summary_and_never_floods_later(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    page = [item("V-1"), item("V-2", repeat_count=3), item("V-3", **PAID)]
    send(api_client, token, page, run="day-1")
    got = alerts(session)
    assert got.count(("violations_summary", None)) == 1
    assert not {"unpaid_fine", "repeat", "new"} & set(topics(session))
    summary = session.query(Alert).filter_by(kind="violations_summary").one()
    assert "2 بغرامة غير مسددة" in summary.message and "1 مكررة" in summary.message
    send(api_client, token, page, run="day-2")             # the same list the next day
    assert not {"unpaid_fine", "repeat"} & set(topics(session))


# --- the read API ------------------------------------------------------------------------


def test_the_summary_and_the_filter_count_unpaid_and_repeated_in_scope(
        api_client: TestClient, session: Session, token: str, grant,  # noqa: ANN001, F811
        branch: Branch) -> None:
    send(api_client, token, [item("V-1", repeat_count=2), item("V-2", **PAID),
                             item("V-3", license_no="NOT-OURS", fine_amount="250.50"),
                             item("V-4", fine_amount="0")])
    grant("admin@v.test", "admin")
    grant("officer@v.test", "branch_officer", "branch", branch.code)
    s = api_client.get("/api/v1/violations/summary", headers=auth("admin@v.test")).json()
    assert (s["unpaid_fines"], s["repeated"]) == (2, 1)
    assert s["unpaid_fines_total"] == "1750.50"            # a string, as the contract says
    s = api_client.get("/api/v1/violations/summary", headers=auth("officer@v.test")).json()
    assert (s["unpaid_fines"], s["unpaid_fines_total"], s["repeated"]) == (1, "1500.00", 1)
    r = api_client.get("/api/v1/violations?invoice_status=paid", headers=auth("admin@v.test"))
    assert [v["violation_no"] for v in r.json()] == ["V-2"]
    r = api_client.get("/api/v1/violations?invoice_status=x", headers=auth("admin@v.test"))
    assert r.status_code == 422


# --- tenancy -----------------------------------------------------------------------------


def test_another_tenants_robot_writes_and_alerts_only_its_own_tenant(
        api_client: TestClient, session: Session, token: str) -> None:  # noqa: F811
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.commit()
    theirs = clients.create(session, "other-co", audit.CLI, key="their_robot",
                            display_name_ar="روبوت", actions=[ACTION])
    session.commit()
    send(api_client, theirs.token, [], run="first")
    send(api_client, theirs.token, [item(cr_number=CR, repeat_count=4, **DETAILS)])
    v = row(session)
    assert (v.tenant_id, v.asset_id, v.invoice_no) == ("other-co", None, DETAILS["invoice_no"])
    made = session.query(Alert).filter(Alert.topic.in_(("unpaid_fine", "repeat"))).all()
    assert len(made) == 2 and {a.tenant_id for a in made} == {"other-co"}

