"""The Balady renewal v3: the robot submits first, the dependency guard before it, and the
system's `in_renewal` status (docs/features/renewal-submit-first.md, owner 2026-12-17)."""
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.models import IN_RENEWAL, MANUAL_STATUSES, Asset, AuditLog, Branch, Case, Company, Tenant
from app.portals import registry
from app.services import (
    asset_status,
    engine,
    handoff,
    renewal_status,
    robot_guards,
    robot_results,
    supersede,
)
from app.services import robots as svc
from app.services.cases import open_due_cases
from app.services.master_sheet import STATUSES
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today
from orchestrator.contract import OUTPUT_KEYS, ROBOT_CONTRACT_VERSION

from . import test_robots as base
from .conftest import TODAY, auth
from .renewal_v2 import v2_adapter
from .steps import step_keys, task_keys
from .test_cases import _asset
from .test_renewal_close import _download
from .test_robots import MANAGER, OPERATOR, T0, principal

storage = base.storage          # fixtures
world = base.world

ADMIN = "admin@deraah.test"


def submit_task(session: Session, case: Case):  # noqa: ANN201
    engine.step_case(session, T, case.id, T0)
    session.expire_all()
    [task] = [t for t in case.tasks if t.step.key == "submit_renewal"]
    return task


def robot_submits(session: Session, case: Case) -> int:
    """The operator runs the submission robot and it reports `done`. Returns the run id."""
    task = submit_task(session, case)
    run, _ = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    body = {"status": "done", "contract_version": str(ROBOT_CONTRACT_VERSION),
            "output": {k: "REQ-1" if k == "request_number" else "x"
                       for k in OUTPUT_KEYS["submit_renewal"]}}
    robot_results.record_result(session, run, body, T0)
    return run.id


def test_a_new_case_starts_with_the_robots_submission(session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    assert (case.template.version, step_keys(case)[0]) == (3, "submit_renewal")
    assert "check_requirements" not in {s.key for s in case.template.steps}
    task = submit_task(session, case)
    assert (task.state, task.step.type) == ("pending", "robot")
    assert engine.step_case(session, T, case.id, T0).action == "wait"   # the operator's


def test_a_case_opened_on_v2_keeps_its_version(session: Session, branch: Branch) -> None:
    _asset(session, branch.id, "balady", 30, number="LIC-OLD")
    _asset(session, branch.id, "civil_defense", 400, number="CD-1")
    registry.register(v2_adapter())                    # the code before this change
    try:
        [old] = open_due_cases(session, today=TODAY)
    finally:
        registry.unregister("balady")
    second = Branch(tenant_id=T, company_id=branch.company_id, code="RYD-002", name="B2")
    session.add(second)
    session.flush()
    _asset(session, second.id, "balady", 20, number="LIC-NEW")
    _asset(session, second.id, "civil_defense", 400, number="CD-2")
    [new] = open_due_cases(session, today=TODAY)
    engine.step_case(session, T, old.id, T0)
    session.expire_all()
    assert (old.template.version, old.template.is_active) == (2, False)
    assert [t.step.key for t in old.tasks] == ["check_requirements"]
    assert (new.template.version, task_keys(new)[0]) == (3, "submit_renewal")


def test_the_robots_submission_makes_the_license_in_renewal_audited(
        session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    run_id = robot_submits(session, case)
    session.expire_all()
    asset = case.asset
    assert (asset.status, asset.status_before_renewal) == (IN_RENEWAL, "active")
    [row] = session.query(AuditLog).filter_by(action="asset.in_renewal").all()
    assert (row.actor, row.entity_id) == ("system", str(asset.id))
    assert (row.after["case_id"], row.after["run_id"]) == (case.id, run_id)
    assert row.before == {"status": "active"}


def test_a_person_who_submits_by_hand_makes_it_in_renewal_too(
        session: Session, world: dict) -> None:
    case = world["cases"]["RYD-002"]
    session.query(Asset).filter_by(kind="civil_defense").update({"status": "suspended"})
    session.commit()
    task = submit_task(session, case)             # the guard: Civil Defense not valid
    assert task.check_result["handoff"] and "الدفاع المدني" in task.check_result["reason"]
    assert task.state == "escalated" and case.asset.status == "active"
    handoff.close_handoff(session, principal(session, MANAGER), task.id,
                          "قُدِّم الطلب يدويًا على البوابة", now=T0)
    session.expire_all()
    assert case.asset.status == IN_RENEWAL
    row = session.query(AuditLog).filter_by(action="asset.in_renewal").one()
    assert (row.after["case_id"], row.after["run_id"]) == (case.id, None)


def test_the_guard_refuses_the_run_and_hands_the_step_to_a_person(
        session: Session, world: dict) -> None:
    case = world["cases"]["JED-014"]
    cd = session.query(Asset).filter_by(kind="civil_defense", number="CD-JED-014").one()
    cd.expiry_date = case.asset.expiry_date - timedelta(days=1)  # ends before Balady
    session.commit()
    [task] = [t for t in case.tasks if t.step.key == "submit_renewal"]
    with pytest.raises(svc.RobotError) as refused:
        svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert refused.value.status == 409 and "الدفاع المدني" in refused.value.message
    engine.step_case(session, T, case.id, T0)
    session.expire_all()
    assert task.state == "escalated" and task.check_result["handoff"]
    assert case.asset.status == "active"                       # nothing was submitted


def test_cancelling_the_case_brings_the_previous_status_back(
        session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    robot_submits(session, case)
    session.expire_all()
    old = case.asset
    new = Asset(tenant_id=T, branch_id=old.branch_id, kind="balady", number="LIC-NEXT",
                expiry_date=old.expiry_date, status="active")
    session.add(new)
    session.flush()
    supersede.supersede(session, new, svc.audit.CLI, T0, case_action="cancel")
    session.commit()
    session.expire_all()
    assert (case.state, old.status, old.status_before_renewal) == ("cancelled", "active", None)
    ended = session.query(AuditLog).filter_by(action="asset.renewal_ended").one()
    assert (ended.actor, ended.after["case_id"], ended.after["status"]) == (
        "system", case.id, "active")


def test_the_guard_stays_out_once_the_robot_submitted(session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    robot_submits(session, case)
    cd = session.query(Asset).filter_by(kind="civil_defense", number="CD-RYD-001").one()
    cd.status = "suspended"                    # edited after the submission
    session.commit()
    [task] = [t for t in case.tasks if t.step.key == "submit_renewal"]
    task.state = "checking"                    # the agent has not checked the output yet
    assert robot_guards.dependency_guard(session, task, T0) is None
    assert not (task.check_result or {}).get("handoff")


def test_the_authority_wins_over_in_renewal(session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    robot_submits(session, case)
    asset, _ = asset_status.set_status(session, principal(session, MANAGER), case.asset_id,
                                       "suspended", "مخالفة اشتراطات", now=T0)
    assert (asset.status, asset.status_before_renewal) == ("suspended", None)
    other = world["cases"]["RYD-002"]
    asset_status.set_status(session, principal(session, MANAGER), other.asset_id,
                            "cancelled", "إلغاء من الأمانة", now=T0)
    session.expire_all()
    assert renewal_status.mark_submitted(session, submit_task(session, other), T0) is False
    assert other.asset.status == "cancelled"


@pytest.mark.parametrize("authority", ["suspended", "cancelled"])
def test_closing_with_a_new_expiry_keeps_the_authoritys_status(
        session: Session, world: dict, authority: str) -> None:
    case = world["cases"]["RYD-001"]
    robot_submits(session, case)
    asset_status.set_status(session, principal(session, MANAGER), case.asset_id, authority,
                            "قرار من الجهة المُصدِرة", now=T0)
    session.expire_all()
    _download(session, case, "2028-01-31")
    engine.close_case(session, case, T0)
    session.commit()
    asset = session.get(Asset, case.asset_id)
    assert (asset.expiry_date.isoformat(), asset.status) == ("2028-01-31", authority)
    assert asset.status_before_renewal is None and asset.expiry_update_due_at is None
    renewed = session.query(AuditLog).filter_by(action="asset.renewed").one()
    assert renewed.after["status"] == authority


def test_no_person_can_set_in_renewal(api_client: TestClient, session: Session,
                                      world: dict, grant) -> None:  # noqa: ANN001
    grant(ADMIN, "admin")
    asset_id = world["cases"]["RYD-001"].asset_id
    r = api_client.post(f"/api/v1/assets/{asset_id}/status", json={"status": IN_RENEWAL},
                        headers=auth(ADMIN))
    assert r.status_code == 422
    r = api_client.get(f"/api/v1/assets/{asset_id}/status-preview",
                       params={"status": IN_RENEWAL}, headers=auth(ADMIN))
    assert r.status_code == 422
    assert IN_RENEWAL not in MANUAL_STATUSES and IN_RENEWAL not in STATUSES.values()
    assert session.get(Asset, asset_id).status == "active"


def test_expired_stays_expired_and_the_band_list_matches_the_card(
        api_client: TestClient, session: Session, world: dict, grant) -> None:  # noqa: ANN001
    grant(ADMIN, "admin")
    for code in ("RYD-001", "RYD-002"):
        robot_submits(session, world["cases"][code])
    session.expire_all()
    day = riyadh_today()                                       # the dashboard's own date
    world["cases"]["RYD-001"].asset.expiry_date = day + timedelta(days=40)
    late = world["cases"]["RYD-002"].asset
    late.expiry_date = day - timedelta(days=3)                 # expired and in_renewal
    _other_tenant_in_renewal(session)
    session.commit()
    totals = api_client.get("/api/v1/dashboard/licenses", headers=auth(ADMIN)).json()["totals"]
    listed = api_client.get("/api/v1/assets", params={"band": "in_renewal"},
                            headers=auth(ADMIN)).json()
    assert totals["in_renewal"] == len(listed) == 1
    assert listed[0]["id"] == world["cases"]["RYD-001"].asset_id
    by_status = api_client.get("/api/v1/assets", params={"status": IN_RENEWAL},
                               headers=auth(ADMIN)).json()
    assert {a["id"] for a in by_status} == {world["cases"][c].asset_id
                                            for c in ("RYD-001", "RYD-002")}
    assert late.id in {a["id"] for a in api_client.get(
        "/api/v1/assets", params={"band": "expired"}, headers=auth(ADMIN)).json()}


def _other_tenant_in_renewal(session: Session) -> Asset:
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    co = Company(tenant_id="other", name="Other Co")
    session.add(co)
    session.flush()
    b = Branch(tenant_id="other", company_id=co.id, code="OTH-1", name="OTH-1")
    session.add(b)
    session.flush()
    theirs = Asset(tenant_id="other", branch_id=b.id, kind="balady", number="LIC-OTH",
                   expiry_date=TODAY + timedelta(days=40), status=IN_RENEWAL)
    session.add(theirs)
    session.flush()
    return theirs


def test_the_migration_downgrade_refuses_while_a_license_is_in_renewal(tmp_path: Path) -> None:
    from app.migrations import alembic_config, upgrade_to_head
    eng = create_engine(f"sqlite:///{tmp_path / 'renewal.db'}")
    upgrade_to_head(eng)
    with eng.begin() as c:
        c.execute(text("INSERT INTO companies (tenant_id, name) VALUES ('deraah', 'Co')"))
        c.execute(text("INSERT INTO branches (tenant_id, company_id, code, name, is_active) "
                       "VALUES ('deraah', 1, 'B-1', 'B', 1)"))
        c.execute(text("INSERT INTO assets (tenant_id, branch_id, kind, expiry_date, status, "
                       "status_before_renewal) VALUES ('deraah', 1, 'balady', '2027-01-01', "
                       "'in_renewal', 'active')"))
    with eng.begin() as c:     # the later revisions first: SQLite does not roll back DDL
        command.downgrade(alembic_config(c), "0022_in_renewal")
    with pytest.raises(RuntimeError, match="in_renewal"), eng.begin() as c:
        command.downgrade(alembic_config(c), "0021_branch_management")
    with eng.begin() as c:
        c.execute(text("UPDATE assets SET status = 'active', status_before_renewal = NULL"))
    with eng.begin() as c:
        command.downgrade(alembic_config(c), "0021_branch_management")
    with eng.begin() as c:
        columns = {row[1] for row in c.execute(text("PRAGMA table_info(assets)"))}
    assert "status_before_renewal" not in columns and "status" in columns
    eng.dispose()
