"""Robot registry (owner, 2026-12-08): admins add and edit the UiPath Assistant robots from
the screen, adapters only seed missing defaults, robots:manage is admin-only, every change
is audited; the CLI sets the robot operator; robot and contract versions per run."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AgentStep, AuditLog, PortalAccount, RobotDefinition, User, UserRole
from app.services import robot_results
from app.services import robots as svc
from app.services.handoff import is_handoff
from app.services.robot_definitions import definitions_by_step
from app.services.robot_registry import ensure_robot_setup, set_robot_operator
from app.tenancy import DEFAULT_TENANT_ID as T
from orchestrator.contract import ROBOT_CONTRACT_VERSION

from . import test_robots as base
from .conftest import auth
from .test_robots import ADMIN, MANAGER, OPERATOR, T0, principal, robot_task, use_provider

# The RPA Bridge fixtures: in-memory storage, branches with due Balady cases, balady_main.
storage = base.storage
world = base.world

URL = "/admin/robot-definitions"
NEW = {"key": "balady_submit_v2", "display_name_ar": "روبوت التقديم الجديد",
       "process_name": "Balady_Submit_v2", "step_key": "submit_renewal",
       "account_key": "balady_main"}


@pytest.fixture
def admin(session: Session, grant) -> str:
    grant(ADMIN, "admin")
    ensure_robot_setup(session, T)
    session.commit()
    return ADMIN


def _audit(session: Session, action: str) -> list[AuditLog]:
    return session.query(AuditLog).filter_by(tenant_id=T, action=action).all()


# --- Permissions ----------------------------------------------------------------------------


def test_only_tenant_wide_admins_manage_robots(api_client: TestClient, world: dict,
                                               admin: str, grant) -> None:
    region_admin = "region.admin@deraah.test"
    grant(region_admin, "admin", "region", "central")
    for email in (MANAGER, OPERATOR, region_admin):
        for path in (URL, "/admin/robot-steps"):
            assert api_client.get(path, headers=auth(email)).status_code == 403
        assert api_client.post(URL, json=NEW, headers=auth(email)).status_code == 403
        assert api_client.patch(f"{URL}/balady_check_status", json={"is_active": False},
                                headers=auth(email)).status_code == 403
    assert api_client.get(URL, headers=auth(admin)).status_code == 200


def test_robot_steps_list_the_steps_a_robot_can_serve(api_client: TestClient,
                                                      admin: str) -> None:
    steps = api_client.get("/admin/robot-steps", headers=auth(admin)).json()
    assert [(s["step_key"], s["step_type"], s["action"]) for s in steps] == [
        ("submit_renewal", "robot", "submit_renewal"),
        ("verify_payment", "agent_check", "verify_payment"),
        ("track_request", "robot", "check_status"),
        ("download_license", "robot", "download_license"),
        ("masar_clearance_request", "robot", "masar_open_request"),     # v4's own steps
        ("masar_clearance_reply", "robot", "masar_read_reply"),
        ("nafath_verify", "agent_check", "read_nafath_status"),          # v5's own steps
        ("attach_documents", "robot", "attach_documents"),
        ("lift_suspension", "robot", "lift_suspension"),      # the situation templates
        ("reissue_license", "robot", "reissue_license")]
    assert {(s["template_kind"], s["account_key"]) for s in steps} == {
        ("balady_renewal", "balady_main"), ("balady_renewal", "masar_main"),
        ("balady_suspension_lift", "balady_main"),
        ("balady_reissue", "balady_main")}
    assert steps[0]["step_name_ar"] == "الدخول وتقديم طلب التجديد"


# --- Add, edit, deactivate -----------------------------------------------------------------


def test_admin_adds_a_robot_and_it_serves_the_step(api_client: TestClient, session: Session,
                                                   admin: str) -> None:
    r = api_client.post(URL, json={**NEW, "is_active": False}, headers=auth(admin))
    assert r.status_code == 201, r.text
    assert r.json() | {"last_robot_version": None} == {
        **NEW, "action": "submit_renewal", "mode": "attended", "provider": "uipath",
        "is_active": False, "last_robot_version": None, "last_contract_version": None,
        "contract_warning": None}
    [row] = _audit(session, "robot_definition.create")
    assert row.entity_id == "balady_submit_v2" and row.after["process_name"] == "Balady_Submit_v2"
    # One active robot per step: the default must be deactivated first.
    r = api_client.patch(f"{URL}/balady_submit_v2", json={"is_active": True},
                         headers=auth(admin))
    assert r.status_code == 409 and "balady_submit_renewal" in r.json()["detail"]
    assert api_client.patch(f"{URL}/balady_submit_renewal", json={"is_active": False},
                            headers=auth(admin)).status_code == 200
    assert api_client.patch(f"{URL}/balady_submit_v2", json={"is_active": True},
                            headers=auth(admin)).status_code == 200
    by_step = definitions_by_step(session, T, "balady_renewal")
    assert by_step["submit_renewal"].key == "balady_submit_v2"
    assert [a.before for a in _audit(session, "robot_definition.update")] == [
        {"is_active": True}, {"is_active": False}]


@pytest.mark.parametrize(("change", "status", "words"), [
    ({"step_key": "nafath_approval"}, 422, "خطوة روبوت"),
    ({"step_key": "no_such_step"}, 422, "خطوة روبوت"),
    ({"account_key": "no_account"}, 422, "حساب البوابة"),
    ({"key": "balady_check_status"}, 409, "بالمفتاح نفسه"),
    ({"key": "Bad Key"}, 422, "مفتاح الروبوت"),
    ({"process_name": "Balady_License"}, 409, "balady_submit_renewal"),
    ({}, 409, "أوقفه أولًا"),
])
def test_refused_robots_say_why_in_arabic(api_client: TestClient, session: Session,
                                          admin: str, change: dict, status: int,
                                          words: str) -> None:
    r = api_client.post(URL, json={**NEW, **change}, headers=auth(admin))
    assert r.status_code == status, r.text
    assert words in r.json()["detail"]
    assert _audit(session, "robot_definition.create") == []


def test_one_process_may_serve_other_actions(api_client: TestClient, admin: str,
                                             session: Session) -> None:
    """Balady_License serves all four actions; process + action is what must be unique."""
    api_client.patch(f"{URL}/balady_check_status", json={"is_active": False},
                     headers=auth(admin))
    body = {**NEW, "key": "balady_status_v2", "step_key": "track_request",
            "process_name": "Balady_Submit_v2"}
    r = api_client.post(URL, json=body, headers=auth(admin))
    assert r.status_code == 201 and r.json()["action"] == "check_status"
    r = api_client.patch(f"{URL}/balady_status_v2", json={"process_name": "Balady_License"},
                         headers=auth(admin))
    assert r.status_code == 409


def test_patch_edits_only_name_process_and_active(api_client: TestClient, session: Session,
                                                  admin: str) -> None:
    url = f"{URL}/balady_download_license"
    assert api_client.patch(f"{URL}/nope", json={"is_active": False},
                            headers=auth(admin)).status_code == 404
    assert api_client.patch(url, json={"step_key": "submit_renewal"},
                            headers=auth(admin)).status_code == 422
    assert api_client.patch(url, json={"display_name_ar": None},
                            headers=auth(admin)).status_code == 422
    assert api_client.patch(url, json={}, headers=auth(admin)).status_code == 200
    assert _audit(session, "robot_definition.update") == []
    r = api_client.patch(url, json={"display_name_ar": "تنزيل", "process_name": "Dl_v3"},
                         headers=auth(admin))
    assert r.status_code == 200 and r.json()["process_name"] == "Dl_v3"
    [row] = _audit(session, "robot_definition.update")
    assert row.before == {"display_name_ar": "روبوت تنزيل الرخصة",
                          "process_name": "Balady_License"}
    assert row.after == {"display_name_ar": "تنزيل", "process_name": "Dl_v3"}


def test_seeding_never_overwrites_an_admin_edit(api_client: TestClient, session: Session,
                                                admin: str) -> None:
    api_client.patch(f"{URL}/balady_verify_payment",
                     json={"process_name": "Pay_v2", "is_active": False}, headers=auth(admin))
    ensure_robot_setup(session, T)
    session.commit()
    d = session.query(RobotDefinition).filter_by(tenant_id=T, key="balady_verify_payment").one()
    assert (d.uipath_process_name, d.is_active) == ("Pay_v2", False)
    rows = session.query(RobotDefinition).filter_by(tenant_id=T).all()
    assert len(rows) == 6                       # the renewal's four and v5's two
    assert sorted(d.key for d in rows if not d.is_active) == [     # v5's: seeded inactive
        "balady_attach_documents", "balady_read_nafath", "balady_verify_payment"]


def test_the_run_launches_the_process_the_admin_set(api_client: TestClient, session: Session,
                                                    world: dict, grant) -> None:
    grant(ADMIN, "admin")
    use_provider(session, "uipath")
    api_client.patch(f"{URL}/balady_submit_renewal", json={"process_name": "Balady_Submit_v2"},
                     headers=auth(ADMIN))
    task = robot_task(session, world["cases"]["RYD-001"])
    _, body = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert body["process_name"] == "Balady_Submit_v2"


# --- The CLI: set-robot-operator -----------------------------------------------------------


def test_set_robot_operator_grants_the_role_and_sets_the_account(session: Session) -> None:
    for _ in range(2):                                   # running it again changes nothing
        set_robot_operator(session, "Owner@Deraah.test", "balady_main", nafath_owner=True,
                           tenant_id=T)
    user = session.query(User).filter_by(tenant_id=T, email="owner@deraah.test").one()
    account = session.query(PortalAccount).filter_by(tenant_id=T, key="balady_main").one()
    assert (account.robot_operator_user_id, account.nafath_owner_user_id) == (user.id, user.id)
    assert session.query(UserRole).filter_by(tenant_id=T, user_id=user.id).count() == 1
    assert len(_audit(session, "user_role.grant")) == 1
    assert len(_audit(session, "portal_account.update")) == 2
    assert {a.actor for a in session.query(AuditLog)} == {"cli"}


def test_set_robot_operator_can_keep_the_nafath_owner(session: Session, grant) -> None:
    owner = grant(MANAGER, "licensing_manager").user_id
    ensure_robot_setup(session, T)
    account = session.query(PortalAccount).filter_by(tenant_id=T, key="balady_main").one()
    account.nafath_owner_user_id = owner
    session.commit()
    set_robot_operator(session, OPERATOR, "balady_main", nafath_owner=False, tenant_id=T)
    session.refresh(account)
    assert account.nafath_owner_user_id == owner
    with pytest.raises(svc.RobotError):
        set_robot_operator(session, "new.person@deraah.test", "no_account",
                           nafath_owner=False, tenant_id=T)
    session.rollback()
    assert session.query(User).filter_by(email="new.person@deraah.test").count() == 0


def test_the_database_keeps_one_active_robot_per_step(session: Session) -> None:
    ensure_robot_setup(session, T)
    session.commit()
    session.add(RobotDefinition(tenant_id=T, key="balady_submit_twin", display_name_ar="x",
                                uipath_process_name="Twin", action="submit_renewal",
                                step_key="submit_renewal", account_key="balady_main",
                                mode="attended", provider="uipath", is_active=True))
    with pytest.raises(IntegrityError):
        session.commit()


# --- Robot and contract versions -----------------------------------------------------------


def _ready_run(session: Session, world: dict) -> tuple:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"], "track_request")
    run, body = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    assert json.loads(body["input_arguments"]["in_BW_Input"])["contract_version"] == str(
        ROBOT_CONTRACT_VERSION)
    return task, run, token


DONE = {"status": "done", "output": {"request_number": "R-1", "portal_status": "تحت الدراسة",
                                     "status": "under_review", "portal_notes": ""}}


def test_matching_contract_records_both_versions(api_client: TestClient, session: Session,
                                                 world: dict, grant) -> None:
    grant(ADMIN, "admin")
    _, run, token = _ready_run(session, world)
    body = {**DONE, "contract_version": str(ROBOT_CONTRACT_VERSION), "robot_version": "1.4.0"}
    r = api_client.post(f"/rpa/runs/{run.id}/result", json=body,
                        headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 204, r.text
    session.refresh(run)
    assert (run.status, run.robot_version, run.contract_version) == (
        "done", "1.4.0", str(ROBOT_CONTRACT_VERSION))
    [row] = [d for d in api_client.get(URL, headers=auth(ADMIN)).json()
             if d["key"] == "balady_check_status"]
    assert (row["last_robot_version"], row["contract_warning"]) == ("1.4.0", None)
    diag = api_client.get("/robots/diagnostics", headers=auth(ADMIN)).json()
    assert diag["config"]["contract_version"] == ROBOT_CONTRACT_VERSION
    [robot] = [d for d in diag["robots"] if d["key"] == "balady_check_status"]
    assert robot["last_robot_version"] == "1.4.0" and robot["contract_warning"] is None


def test_an_old_robot_without_a_contract_version_still_runs_with_a_warning(
        api_client: TestClient, session: Session, world: dict, grant) -> None:
    grant(ADMIN, "admin")
    task, run, token = _ready_run(session, world)
    robot_results.record_result(session, svc.callback_run(session, run.id, token, True),
                                DONE, T0)
    assert (run.status, run.contract_version, task.state) == ("done", None, "checking")
    diag = api_client.get("/robots/diagnostics", headers=auth(ADMIN)).json()
    [robot] = [d for d in diag["robots"] if d["key"] == "balady_check_status"]
    assert "out_ContractVersion" in robot["contract_warning"]


def test_another_contract_version_fails_the_run_and_a_person_takes_the_step(
        session: Session, world: dict) -> None:
    task, run, token = _ready_run(session, world)
    body = {**DONE, "contract_version": "2", "robot_version": "1.3.0"}
    robot_results.record_result(session, svc.callback_run(session, run.id, token, True), body, T0)
    assert (run.status, run.error_code) == ("failed", "ROBOT_CONTRACT_MISMATCH")
    assert run.result_json is None and run.robot_version == "1.3.0"
    assert "إصدار عقد 2" in run.error and str(ROBOT_CONTRACT_VERSION) in run.error
    assert is_handoff(task) and task.state != "checking"
    step = session.query(AgentStep).filter_by(tenant_id=T, task_id=task.id).one()
    assert step.decision == "handoff_human" and "إصدار عقد" in step.summary_ar
    # The robot retries its callback: the same result is answered, another one refused.
    robot_results.record_result(session, run, body, T0)
    with pytest.raises(svc.RobotError) as e:
        robot_results.record_result(session, run, {**body, "contract_version": "4"}, T0)
    assert e.value.status == 409


def test_the_robot_cannot_send_the_mismatch_code_itself(session: Session, world: dict) -> None:
    _, run, token = _ready_run(session, world)
    with pytest.raises(svc.RobotError) as e:
        robot_results.record_result(
            session, svc.callback_run(session, run.id, token, True),
            {"status": "failed", "error_code": "ROBOT_CONTRACT_MISMATCH"}, T0)
    assert e.value.status == 422
