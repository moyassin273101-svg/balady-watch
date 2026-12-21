"""Renewal v4 PR 3c: the licensing manager confirms a branch's Masar name (design §j.1), the
portal accounts list for the robot form, a robot only on a step of its account's portal,
and batch robots / runs in the admin and diagnostics answers."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AuditLog, Case, MasarRequest, PortalAccount, RobotDefinition, Task, Tenant
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now
from tests import test_masar_batch as batch
from tests.conftest import auth
from tests.test_masar_batch import OPEN, _results, _task, _verdicts, _work

case, token = batch.case, batch.token      # the fixtures, shared with test_masar_batch
ADMIN, MANAGER, OTHER = "admin@deraah.test", "manager@deraah.test", "officer@deraah.test"
URL = "/api/v1/admin/robot-definitions"


@pytest.fixture
def uncertain(api_client: TestClient, session: Session, grant, case: Case,  # noqa: ANN001
              token: str) -> Task:
    """A Masar open task the robot could not match: escalated to the licensing manager."""
    grant(MANAGER, "licensing_manager")
    w = _work(api_client, token)
    task = _task(session, case, OPEN)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": task.id, "status": "failed", "error_code": "BRANCH_MATCH_UNCERTAIN",
         "candidates": [{"name": "العليا - الرياض", "score": 0.8}]}])
    assert _verdicts(r) == ["recorded"]
    session.expire_all()
    assert task.state == "escalated"
    return task


def _confirm(client: TestClient, task: Task, name: str, who: str = MANAGER) -> object:
    return client.post(f"/api/v1/tasks/{task.id}/masar-branch", headers=auth(who),
                       json={"masar_branch_name": name})


# --- Confirm the branch name in Masar ---------------------------------------------------


def test_the_manager_confirms_the_name_and_the_robot_gets_the_task_again(
        api_client: TestClient, session: Session, uncertain: Task, token: str) -> None:
    r = _confirm(api_client, uncertain, "  العليا -  الرياض ")
    assert r.status_code == 200, r.text                                  # type: ignore[attr-defined]
    session.expire_all()
    assert uncertain.state == "pending" and uncertain.assignee_id is None
    assert uncertain.case.asset.branch.masar_branch_name == "العليا - الرياض"
    row = session.query(AuditLog).filter_by(action="branch.masar_name").one()
    assert row.actor == MANAGER and row.after["task_id"] == uncertain.id
    [item] = _work(api_client, token)["items"]
    assert item["work_id"] == uncertain.id and item["masar_branch_name"] == "العليا - الرياض"
    assert item["attempt"] == 1


@pytest.mark.parametrize("name", ["   ", "ع" * 201])
def test_an_empty_or_long_name_is_422(api_client: TestClient, session: Session,
                                      uncertain: Task, name: str) -> None:
    assert _confirm(api_client, uncertain, name).status_code == 422  # type: ignore[attr-defined]
    session.expire_all()
    assert uncertain.state == "escalated" and uncertain.case.asset.branch.masar_branch_name is None


def test_a_task_not_waiting_for_a_name_is_409(api_client: TestClient, session: Session,
                                              uncertain: Task) -> None:
    uncertain.state = "pending"                       # back with the robot
    session.commit()
    assert _confirm(api_client, uncertain, "العليا").status_code == 409  # type: ignore[attr-defined]
    uncertain.state = "escalated"
    session.add(MasarRequest(tenant_id=T, case_id=uncertain.case_id, task_id=uncertain.id,
                             request_no="MS-1", state="opened"))     # already opened
    session.commit()
    assert _confirm(api_client, uncertain, "العليا").status_code == 409  # type: ignore[attr-defined]


def _fail_three_times(client: TestClient, session: Session, task: Task, token: str,
                      code: str | None) -> None:
    """Three failed attempts (a reported code, or a lease that lapsed): escalated."""
    for _ in range(3):
        w = _work(client, token)
        if code is None:
            session.refresh(task)
            task.batch_claimed_until = utc_now() - timedelta(seconds=1)
            session.commit()
        else:
            r = _results(client, token, w["claim_id"], [
                {"work_id": task.id, "status": "failed", "error_code": code}])
            assert _verdicts(r) == ["recorded"]
    _work(client, token)
    session.expire_all()
    assert task.state == "escalated"


@pytest.mark.parametrize("code", ["REQUEST_NO_NOT_READ", "RETRY_NEEDS_CHECK", None])
def test_only_an_uncertain_branch_escalation_can_be_confirmed(
        api_client: TestClient, session: Session, grant, case: Case, token: str,  # noqa: ANN001
        code: str | None) -> None:
    """Escalated after three failures (or three lapsed leases): 409, nothing stored."""
    grant(MANAGER, "licensing_manager")
    task = _task(session, case, OPEN)
    _fail_three_times(api_client, session, task, token, code)
    r = _confirm(api_client, task, "العليا")
    assert r.status_code == 409 and "ليست بانتظار تأكيد" in r.json()["detail"]  # type: ignore[attr-defined]
    session.expire_all()
    assert task.state == "escalated" and task.case.asset.branch.masar_branch_name is None


def test_a_later_escalation_replaces_the_uncertain_reason(
        api_client: TestClient, session: Session, uncertain: Task, token: str) -> None:
    assert _confirm(api_client, uncertain, "العليا").status_code == 200  # type: ignore[attr-defined]
    _fail_three_times(api_client, session, uncertain, token, "RETRY_NEEDS_CHECK")
    assert _confirm(api_client, uncertain, "العليا 2").status_code == 409  # type: ignore[attr-defined]


def test_someone_else_cannot_confirm(api_client: TestClient, session: Session, grant,  # noqa: ANN001
                                     uncertain: Task) -> None:
    grant(OTHER, "branch_officer", "branch", "RYD-001")
    assert _confirm(api_client, uncertain, "العليا", OTHER).status_code == 403  # type: ignore[attr-defined]
    assert _confirm(api_client, uncertain, "العليا", "nobody@deraah.test"  # no role at all
                    ).status_code in (401, 403)                          # type: ignore[attr-defined]


def test_another_tenants_task_is_404(api_client: TestClient, session: Session, grant,  # noqa: ANN001
                                     branch) -> None:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    batch._setup_tenant(session, "other")
    theirs = _task(session, batch._case(session, branch.id, tid="other", number="LIC-X"), OPEN)
    theirs.state = "escalated"
    session.commit()
    assert _confirm(api_client, theirs, "العليا").status_code == 404  # type: ignore[attr-defined]


# --- Portal accounts for the robot form ------------------------------------------------


def test_portal_accounts_list_has_no_credentials_and_only_this_tenant(
        api_client: TestClient, session: Session, grant, token: str) -> None:  # noqa: ANN001
    grant(ADMIN, "admin")
    ensure_robot_setup(session, T)
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    session.add(PortalAccount(tenant_id="other", key="theirs", portal="balady",
                              display_name_ar="حسابهم", credential_asset="Secret_Asset"))
    session.commit()
    r = api_client.get("/api/v1/admin/portal-accounts", headers=auth(ADMIN))
    assert r.status_code == 200
    assert [(a["key"], a["portal"]) for a in r.json()] == [("balady_main", "balady"),
                                                         ("masar_main", "masar")]
    assert all(set(a) == {"key", "portal", "display_name_ar"} for a in r.json())
    grant(MANAGER, "licensing_manager")
    assert api_client.get("/api/v1/admin/portal-accounts",
                          headers=auth(MANAGER)).status_code == 403


# --- A robot serves a step of its account's portal -------------------------------------


def test_a_robot_on_a_step_of_another_portal_is_422(api_client: TestClient, session: Session,
                                                    grant, token: str) -> None:  # noqa: ANN001
    grant(ADMIN, "admin")
    ensure_robot_setup(session, T)
    session.commit()
    body = {"key": "wrong_portal", "display_name_ar": "روبوت", "process_name": "P_X",
            "step_key": "submit_renewal", "account_key": "masar_main"}
    r = api_client.post(URL, json=body, headers=auth(ADMIN))
    assert r.status_code == 422 and "قالب بوابة هذا الحساب" in r.json()["detail"]
    right = body | {"key": "right_portal", "account_key": "balady_main"}
    assert api_client.post(URL, json=right | {"is_active": False},
                           headers=auth(ADMIN)).status_code == 201


def test_activating_a_robot_on_a_step_of_another_portal_is_422(
        api_client: TestClient, session: Session, grant, token: str) -> None:  # noqa: ANN001
    grant(ADMIN, "admin")
    ensure_robot_setup(session, T)
    session.add(RobotDefinition(tenant_id=T, key="legacy", display_name_ar="قديم",
                                uipath_process_name="P_L", action="submit_renewal",
                                step_key="submit_renewal", account_key="masar_main",
                                is_active=False))
    session.commit()
    r = api_client.patch(f"{URL}/legacy", json={"is_active": True}, headers=auth(ADMIN))
    assert r.status_code == 422, r.text
    ok = api_client.patch(f"{URL}/legacy", json={"display_name_ar": "قديم 2"},
                          headers=auth(ADMIN))
    assert ok.status_code == 200                      # an inactive robot may be renamed
    good = api_client.patch(f"{URL}/balady_check_status", json={"display_name_ar": "متابعة"},
                            headers=auth(ADMIN))
    assert good.status_code == 200


# --- Batch robots and runs in admin answers --------------------------------------------


def test_batch_robots_and_their_failed_runs_are_listed(api_client: TestClient, grant,  # noqa: ANN001
                                                       uncertain: Task) -> None:
    grant(ADMIN, "admin")
    robots = api_client.get(URL, headers=auth(ADMIN))
    assert robots.status_code == 200, robots.text
    assert {r["mode"] for r in robots.json() if r["action"].startswith("masar_")} == {"batch"}
    diag = api_client.get("/api/v1/robots/diagnostics", headers=auth(MANAGER))
    assert diag.status_code == 200, diag.text
    assert any(f["mode"] == "batch" for f in diag.json()["recent_failures"])


def test_the_two_robot_action_lists_match() -> None:
    from app.models import ROBOT_ACTIONS
    from app.portals.base import ROBOT_ACTIONS as ADAPTER_ACTIONS
    assert ADAPTER_ACTIONS == ROBOT_ACTIONS
