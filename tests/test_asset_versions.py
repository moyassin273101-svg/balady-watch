"""Asset versions and statuses (license intake): one current license per branch and kind,
history kept, the rule for a running case, suspended / cancelled alerts, and a license's
documents with download links. Fake data only."""
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app import rules
from app.models import (
    Alert,
    Asset,
    AuditLog,
    Branch,
    Case,
    Document,
    RobotDefinition,
    RobotRun,
)
from app.services import audit, supersede
from app.services.assets import AssetFilters, list_assets, summary
from app.services.case_opening import open_due_cases
from app.services.checks import run_checks
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today
from tests.conftest import auth

from .steps import open_task

MANAGER, OFFICER, VIEWER, FAR = ("manager@versions.test", "officer@versions.test",
                                 "viewer@versions.test", "far@versions.test")
DAY = riyadh_today()
NOW = datetime(2026, 12, 13, 9, 0)
ACTOR = audit.Actor("tester@versions.test")


@pytest.fixture
def make(session: Session, branch: Branch) -> Callable[..., Asset]:
    def _make(kind: str = "balady", days: int = 30, number: str = "B-1",
              status: str = "active", on: Branch | None = None) -> Asset:
        asset = Asset(tenant_id=T, branch_id=(on or branch).id, kind=kind, number=number,
                      expiry_date=DAY + timedelta(days=days), status=status)
        session.add(asset)
        session.flush()
        return asset
    return _make


def renew(session: Session, old: Asset, days: int, action: str | None = None) -> Asset:
    new = Asset(tenant_id=T, branch_id=old.branch_id, kind=old.kind, number="B-2",
                expiry_date=DAY + timedelta(days=days))
    session.add(new)
    session.flush()
    supersede.supersede(session, new, ACTOR, NOW, action)
    session.commit()
    return new


def open_case_for(session: Session, asset: Asset) -> Case:
    [case] = open_due_cases(session, DAY)
    assert case.asset_id == asset.id
    return case


def audit_rows(session: Session, action: str) -> list[AuditLog]:
    return session.query(AuditLog).filter_by(action=action).order_by(AuditLog.id).all()


def test_one_current_license_per_branch_and_kind_and_nothing_is_deleted(
        session: Session, make) -> None:  # noqa: ANN001
    first = make()
    cd = make(kind="civil_defense", number="CD-1")
    second = renew(session, first, 400)
    third = renew(session, second, 800)
    rows = session.query(Asset).filter_by(kind="balady").order_by(Asset.id).all()
    assert [r.id for r in rows] == [first.id, second.id, third.id]       # history kept
    assert [r.superseded_by_id for r in rows] == [second.id, third.id, None]
    assert rows[0].superseded_at == NOW and rows[0].status == "active"   # state untouched
    assert [a.id for a in supersede.current_versions(session, T, first.branch_id,
                                                     "balady")] == [third.id]
    assert cd.superseded_at is None                                      # another kind
    [row] = audit_rows(session, "asset.supersede")[:1]
    assert (row.entity_id, row.actor) == (str(first.id), ACTOR.label)
    assert row.after["superseded_by_id"] == second.id


def test_other_documents_are_replaced_only_when_picked(session: Session, make,  # noqa: ANN001
                                                       branch: Branch) -> None:
    health, lease = make(kind="other", number="H-1"), make(kind="other", number="L-1")
    permit = make(kind="other", number="P-1", days=400)
    supersede.supersede(session, permit, ACTOR, NOW)                  # a new document
    assert health.superseded_at is None and lease.superseded_at is None
    renewed = make(kind="other", number="H-2", days=500)
    archived = supersede.supersede(session, renewed, ACTOR, NOW, picked_id=health.id)
    assert archived == [health] and health.superseded_by_id == renewed.id
    assert lease.superseded_at is None and permit.superseded_at is None


def test_another_branch_is_not_touched(session: Session, make, branch: Branch) -> None:  # noqa: ANN001
    elsewhere = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014",
                       name="فرع التحلية")
    session.add(elsewhere)
    session.flush()
    theirs = make(on=elsewhere)
    renew(session, make(), 400)
    assert theirs.superseded_at is None


def test_a_later_expiry_closes_the_running_case_as_renewed(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    assert supersede.plan(session, T, old.branch_id, "balady",
                          DAY + timedelta(days=400)).case_rule == "close"
    new = renew(session, old, 400)
    session.refresh(case)
    assert (case.state, case.closed_at, case.asset_id) == ("closed", NOW, old.id)
    assert {t.state for t in case.tasks} == {"cancelled"}
    [row] = [r for r in audit_rows(session, "case.close")]
    assert row.after == {"state": "closed", "reason": "superseded", "asset_id": old.id,
                         "superseded_by": new.id}
    assert audit_rows(session, "asset.supersede")[0].after["case"] == "closed"
    assert open_due_cases(session, DAY) == []           # nothing reopens on the archive


def test_an_expiry_that_is_not_later_needs_a_decision(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    session.commit()
    with pytest.raises(supersede.SupersedeError) as refused:
        renew(session, old, 30)
    assert refused.value.code == supersede.DECISION_NEEDED and refused.value.status == 409
    session.rollback()
    assert session.query(Asset).count() == 1 and old.superseded_at is None
    assert session.get(Case, case.id).state == "open"


def test_the_case_can_move_to_the_new_license(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    new = renew(session, old, 20, "transfer")
    session.refresh(case)
    assert (case.asset_id, case.state) == (new.id, "open")
    assert audit_rows(session, "case.transfer")[0].after["asset_id"] == new.id
    assert open_due_cases(session, DAY) == []           # the new license has its case


def test_the_case_can_be_cancelled(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    renew(session, old, 20, "cancel")
    session.refresh(case)
    assert case.state == "cancelled" and audit_rows(session, "case.cancel")


def test_a_working_robot_blocks_the_change(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    [account] = [a for a in ensure_robot_setup(session, T) if a.portal == "balady"][:1]
    definition = session.query(RobotDefinition).filter_by(tenant_id=T).first()
    session.add(RobotRun(tenant_id=T, case_id=case.id, task_id=open_task(case).id,
                         robot_definition_id=definition.id, portal_account_id=account.id,
                         action=definition.action, mode="attended", provider="mock",
                         status="running"))
    session.commit()
    with pytest.raises(supersede.SupersedeError) as refused:
        renew(session, old, 400)
    assert refused.value.code == "case_robot_busy"
    session.rollback()
    assert old.superseded_at is None and session.get(Case, case.id).state == "open"


def test_archived_licenses_leave_checks_lists_and_counts(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=5)
    new = renew(session, old, 400)
    assert run_checks(session, DAY) == []               # the expiring one is archived
    assert open_due_cases(session, DAY) == []
    items, total = list_assets(session, None, tenant_id=T, today=DAY)
    assert (total, [i["id"] for i in items]) == (1, [new.id])
    history, total = list_assets(session, None, AssetFilters(include_archived=True),
                                 tenant_id=T, today=DAY)
    assert total == 2 and history[0]["superseded_by_id"] == new.id
    assert summary(session, None, None, today=DAY, tenant_id=T)["assets_total"] == 1


def test_suspended_and_cancelled_are_critical_whatever_the_date(make) -> None:  # noqa: ANN001
    for status in ("suspended", "cancelled"):
        level, message = rules.evaluate(make(days=900, status=status), DAY)
        assert level == "critical" and message == rules.STATUS_ALERTS[status]
    assert rules.evaluate(make(days=900), DAY) is None


def test_a_cancelled_license_opens_no_renewal_case(session: Session, make) -> None:  # noqa: ANN001
    make(days=10, status="cancelled")
    suspended = make(kind="balady", days=10, number="B-9", status="suspended",
                     on=None)
    assert [c.asset_id for c in open_due_cases(session, DAY)] == [suspended.id]


def test_a_suspended_civil_defense_certificate_is_not_a_valid_one(
        session: Session, make, branch: Branch) -> None:  # noqa: ANN001
    balady = make(days=100)
    cd = make(kind="civil_defense", days=300, number="CD-1")
    session.commit()
    session.refresh(branch)
    assert rules.check_dependencies(balady) == []
    cd.status = "suspended"
    assert rules.check_dependencies(balady) == [
        "شهادة الدفاع المدني موقوفة أو ملغاة — عالجها أولاً"]


@pytest.fixture
def people(grant, branch: Branch, session: Session) -> Branch:  # noqa: ANN001
    far = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014",
                 name="فرع التحلية")
    session.add(far)
    session.commit()
    grant(MANAGER, "licensing_manager", "branch", branch.code)
    grant(OFFICER, "branch_officer", "branch", branch.code)
    grant(VIEWER, "viewer", "branch", branch.code)
    grant(FAR, "licensing_manager", "branch", far.code)
    return far


def set_status(client, asset_id: int, who: str = MANAGER, **body):  # noqa: ANN001, ANN003, ANN202
    return client.post(f"/api/v1/assets/{asset_id}/status", json=body, headers=auth(who))


def test_suspending_a_license_raises_a_critical_alert_at_once(
        api_client, session, make, people) -> None:  # noqa: ANN001
    asset = make(days=500)
    session.commit()
    r = set_status(api_client, asset.id, status="suspended", reason="مخالفة اشتراطات")
    assert r.status_code == 200, r.text
    assert r.json() == {"id": asset.id, "status": "suspended",
                        "status_reason": "مخالفة اشتراطات", "opened_case_id": None}
    session.expire_all()
    [alert] = session.query(Alert).all()
    assert (alert.asset_id, alert.level) == (asset.id, "critical")
    [row] = audit_rows(session, "asset.status")
    assert row.before["status"] == "active" and row.after["status"] == "suspended"
    assert row.actor == MANAGER
    assert set_status(api_client, asset.id, status="suspended",
                      reason="مخالفة اشتراطات").status_code == 200     # no second alert
    assert session.query(Alert).count() == 1
    assert [a.level for a in run_checks(session, DAY + timedelta(days=1))] == ["critical"]
    back = set_status(api_client, asset.id, status="active")
    assert back.json()["status_reason"] is None


def test_status_change_rules_and_scope(api_client, session, make, people) -> None:  # noqa: ANN001
    asset = make(days=500)
    theirs = make(days=500, on=people)
    old = make(kind="civil_defense", days=10, number="CD-1")
    renew(session, old, 400)
    assert set_status(api_client, asset.id, status="cancelled").status_code == 422  # reason
    assert set_status(api_client, asset.id, status="renewing",
                      reason="x").status_code == 422
    assert set_status(api_client, asset.id, status="cancelled", reason="x",
                      extra=1).status_code == 422
    assert set_status(api_client, theirs.id, status="cancelled",
                      reason="x").status_code == 404                  # another branch
    assert set_status(api_client, old.id, status="cancelled", reason="x").status_code == 409
    for who in (OFFICER, VIEWER):
        assert set_status(api_client, asset.id, who, status="cancelled",
                          reason="x").status_code == 403
    session.expire_all()
    assert session.query(Alert).count() == 0 and asset.status == "active"


def test_documents_of_a_license_with_short_lived_links(
        api_client, session, make, people, memory_storage) -> None:  # noqa: ANN001
    asset = make(days=30)
    case = open_case_for(session, asset)
    session.add_all([
        Document(tenant_id=T, asset_id=asset.id, kind="license_certificate",
                 s3_key=f"{T}/license-intake/abc.pdf", filename="cert.pdf",
                 content_type="application/pdf", size=10),
        Document(tenant_id=T, case_id=case.id, kind="evidence",
                 s3_key=f"{T}/cases/{case.id}/uploads/1-proof.pdf", filename="proof.pdf",
                 content_type="application/pdf", size=20)])
    theirs = make(days=30, on=people)
    session.commit()
    url = f"/api/v1/assets/{asset.id}/documents"
    docs = api_client.get(url, headers=auth(MANAGER)).json()
    assert [(d["filename"], d["case_id"]) for d in docs] == [("proof.pdf", case.id),
                                                             ("cert.pdf", None)]
    assert all(d["download_url"].startswith("memory://") and d["expires_in"] == 300
               and d["asset_id"] == asset.id for d in docs)
    [row] = audit_rows(session, "document.links")
    assert row.entity_id == str(asset.id) and "memory://" not in str(row.after)
    assert api_client.get(f"/api/v1/assets/{theirs.id}/documents",
                          headers=auth(MANAGER)).status_code == 404
    assert api_client.get(url, headers=auth(FAR)).status_code == 404
    assert api_client.get("/api/v1/assets/2147483647/documents",
                          headers=auth(MANAGER)).status_code == 404
    assert api_client.get(url).status_code == 401


def test_the_asset_list_shows_history_only_when_asked(api_client, session, make,  # noqa: ANN001
                                                      people) -> None:  # noqa: ANN001
    old = make(days=30)
    new = renew(session, old, 400)
    listed = api_client.get("/api/v1/assets", headers=auth(VIEWER)).json()
    assert [a["id"] for a in listed] == [new.id]
    both = api_client.get("/api/v1/assets", params={"include_archived": "true"},
                          headers=auth(VIEWER)).json()
    assert {a["id"]: a["superseded_by_id"] for a in both} == {old.id: new.id, new.id: None}
    assert [l["id"] for l in api_client.get("/api/v1/licenses",
                                            headers=auth(VIEWER)).json()] == [new.id]
    counts = api_client.get("/api/v1/dashboard/summary", headers=auth(VIEWER)).json()
    assert (counts["assets_total"], counts["suspended"], counts["cancelled"]) == (1, 0, 0)


def test_ending_a_case_is_decided_on_the_plan_that_is_applied(session: Session, make) -> None:  # noqa: ANN001
    old = make(days=30)
    case = open_case_for(session, old)
    new = make(days=400, number="B-2")
    with pytest.raises(supersede.SupersedeError) as refused:
        supersede.supersede(session, new, ACTOR, NOW, may_settle=False)
    assert refused.value.status == 403 and case.state != "closed"
    assert old.superseded_at is None


def test_several_running_cases_are_never_settled_by_guessing(session: Session, make) -> None:  # noqa: ANN001
    first, second = make(days=30), make(days=40, number="B-0")      # data before versions
    assert len(open_due_cases(session, DAY)) == 2
    new = make(days=400, number="B-2")
    with pytest.raises(supersede.SupersedeError) as refused:
        supersede.supersede(session, new, ACTOR, NOW)
    assert refused.value.status == 409 and "أكثر من حالة" in refused.value.message
    assert first.superseded_at is None and second.superseded_at is None
