"""Cancelling a robot run that is already running: it becomes `cancelled` (audited), the
account goes to the next run, the run's console is told to stop, and a late callback is
refused and never revives it."""
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AuditLog, Document, RobotRun, RobotRunStep, Task, Tenant, User
from app.services import audit, robot_console, robot_guards, robot_results
from app.services import robots as svc
from app.services.access import load_principal as principal_of
from app.services.users import grant_role
from app.timeutil import utc_now

from .conftest import auth
from .test_robot_console import (  # noqa: F401 - fixtures (allow, ready) and constants
    DEVICE,
    NOW,
    OTHER,
    allow,
    ready,
)
from .test_robots import (  # noqa: F401 - fixtures (storage, world) and helpers
    MANAGER,
    OPERATOR,
    T0,
    principal,
    robot_task,
    storage,
    use_provider,
    world,
)

pytestmark = pytest.mark.usefixtures("renewal_v2")
STEP = {"seq": 10, "name": "open_portal", "status": "running"}


@pytest.fixture
def no_console(monkeypatch: pytest.MonkeyPatch) -> None:
    """The run button hands the launch block to the operator's tab (no console process)."""
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "")


def _token(body: dict) -> str:
    return str(json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"])


def _running(session: Session, world: dict, at: datetime | None = T0,  # noqa: F811
             code: str = "RYD-001") -> tuple[RobotRun, str]:
    """A tab-launched run whose robot sent its first callback. `at=None`: the real clock,
    for a test that then calls a route (the route sweeps with the real clock)."""
    use_provider(session, "uipath")
    run, body = svc.request_run(session, principal(session, OPERATOR),
                                robot_task(session, world["cases"][code]).id, at)
    token = _token(body)
    svc.record_step(session, svc.callback_run(session, run.id, token), STEP, None, at)
    assert run.status == "running"
    return run, token


def test_cancelling_a_running_run_cancels_it_audits_and_frees_the_account(
        session: Session, world: dict, no_console: None) -> None:  # noqa: F811
    run, _ = _running(session, world)
    op = principal(session, OPERATOR)
    queued, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-002"]).id, T0)
    assert queued.status == "queued"
    svc.cancel(session, op, run.id, T0)
    session.expire_all()
    run = session.get(RobotRun, run.id)
    assert (run.status, run.finished_at, run.error_code) == ("cancelled", T0, None)
    assert session.get(RobotRun, queued.id).status == "ready"       # the lock went on
    row = session.query(AuditLog).filter_by(action="robot_run.cancel").one()
    assert (row.entity_id, row.outcome, row.actor_user_id) == (str(run.id), "success", op.user_id)
    assert row.after["status"] == "cancelled" and row.tenant_id == run.tenant_id


def test_a_manager_may_cancel_a_running_run_and_a_viewer_may_not(
        api_client: TestClient, session: Session, world: dict, no_console: None,  # noqa: F811
        grant) -> None:  # noqa: ANN001
    grant("viewer@deraah.test", "viewer")
    run, _ = _running(session, world, None)
    url = f"/api/v1/robot-runs/{run.id}/cancel"
    assert api_client.post(url).status_code == 401
    assert api_client.post(url, headers=auth("viewer@deraah.test")).status_code == 403
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "running"
    assert api_client.post(url, headers=auth(MANAGER)).status_code == 204   # robots:cancel_any
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "cancelled"
    again = api_client.post(url, headers=auth(MANAGER))                     # finished: 409
    assert again.status_code == 409 and again.headers["X-Run-Id"] == str(run.id)


def test_a_late_callback_after_cancel_is_refused_and_never_revives_the_run(
        session: Session, world: dict, no_console: None) -> None:  # noqa: F811
    run, token = _running(session, world)
    svc.cancel(session, principal(session, OPERATOR), run.id, T0)
    with pytest.raises(svc.RobotError) as step:                     # steps and files
        svc.callback_run(session, run.id, token)
    assert step.value.status == 409
    for body in ({"status": "done", "output": {"request_number": "R-1"}},
                 {"status": "failed", "error_code": "PORTAL_UNAVAILABLE"}):
        with pytest.raises(svc.RobotError) as result:
            robot_results.record_result(
                session, svc.callback_run(session, run.id, token, True), body, T0)
        assert result.value.status == 409
    session.expire_all()
    run = session.get(RobotRun, run.id)
    assert (run.status, run.result_json, run.error_code) == ("cancelled", None, None)
    assert session.query(RobotRunStep).filter_by(run_id=run.id).count() == 1
    assert session.get(Task, run.task_id).state == "pending"        # not sent to the check
    assert session.query(AuditLog).filter_by(action="robot_run.result").count() == 0


def test_the_callback_routes_answer_409_after_cancel(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        no_console: None, storage) -> None:  # noqa: ANN001, F811
    run, token = _running(session, world, None)
    svc.cancel(session, principal(session, OPERATOR), run.id)
    bearer = {"Authorization": f"Bearer {token}"}
    late = api_client.post(f"/rpa/runs/{run.id}/steps", headers=bearer,
                           data={"meta": json.dumps({**STEP, "seq": 20, "name": "login"})})
    assert late.status_code == 409, late.text
    pdf = api_client.post(f"/rpa/runs/{run.id}/files", headers=bearer,
                          data={"kind": "license_pdf"},
                          files={"file": ("l.pdf", b"%PDF-1.7", "application/pdf")})
    assert pdf.status_code == 409, pdf.text
    done = api_client.post(f"/rpa/runs/{run.id}/result", headers=bearer,
                           json={"status": "done", "output": {"request_number": "R-1"}})
    assert done.status_code == 409, done.text
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "cancelled"
    assert session.query(Document).count() == 0 and not storage.objects
    assert session.query(RobotRunStep).filter_by(run_id=run.id).count() == 1


def test_a_finished_run_is_not_cancelled(session: Session, world: dict,  # noqa: F811
                                         no_console: None) -> None:
    run, _ = _running(session, world)
    svc.finish_run(session, run, "done", None, None, T0)
    session.commit()
    with pytest.raises(svc.RobotError) as e:
        svc.cancel(session, principal(session, OPERATOR), run.id, T0)
    assert e.value.status == 409
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "done"
    assert session.query(AuditLog).filter_by(action="robot_run.cancel").count() == 0


def test_after_a_cancelled_running_submission_the_next_run_checks_the_status(
        session: Session, world: dict, no_console: None) -> None:  # noqa: F811
    """The robot may have reached the portal: no blind re-submission (robot_guards)."""
    run, _ = _running(session, world)
    assert run.action == "submit_renewal"
    op = principal(session, OPERATOR)
    svc.cancel(session, op, run.id, T0)
    # the guard every entry point asks (the run button, the agent, the console harness)
    assert robot_guards.needs_status_check(session, session.get(Task, run.task_id))
    nxt, _ = svc.request_run(session, op, run.task_id, T0)
    assert nxt.action == "check_status"


def test_a_result_that_lands_while_cancel_waits_for_the_row_is_kept(
        session: Session, world: dict, no_console: None,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The result callback holds the run's row lock until it commits; cancel() takes the
    same lock and reads the row again, so it sees `done` and refuses: never over it."""
    run, _ = _running(session, world)
    real, locked = session.refresh, []

    def result_commits_first(obj, *a, **k):  # noqa: ANN001, ANN002, ANN003, ANN202
        locked.append(k.get("with_for_update"))
        session.execute(RobotRun.__table__.update().where(RobotRun.id == run.id)
                        .values(status="done", finished_at=T0))
        return real(obj, *a, **k)
    monkeypatch.setattr(session, "refresh", result_commits_first)
    with pytest.raises(svc.RobotError) as e:
        svc.cancel(session, principal(session, OPERATOR), run.id, T0)
    monkeypatch.undo()
    assert e.value.status == 409 and locked == [True]
    assert session.get(RobotRun, run.id).status == "done"
    assert session.query(AuditLog).filter_by(action="robot_run.cancel").count() == 0
    session.rollback()


def test_another_tenant_cannot_cancel_a_running_run(session: Session, world: dict,  # noqa: F811
                                                    no_console: None) -> None:
    run, _ = _running(session, world)
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.flush()
    user = User(tenant_id="other-co", email="manager@other.test", is_active=True)
    session.add(user)
    session.flush()
    grant_role(session, "other-co", user.id, "licensing_manager", "global", None, audit.SYSTEM)
    session.commit()
    stranger = principal_of(session, user)
    assert stranger.can("robots", "cancel_any")
    with pytest.raises(svc.RobotError) as e:
        svc.cancel(session, stranger, run.id, T0)
    assert e.value.status == 404
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "running"


# --- A run a console holds ---------------------------------------------------------------------


def _console_running(session: Session, run: RobotRun, at: datetime) -> str:
    _, body = robot_console.reserve(session, principal(session, DEVICE), run.id, at)
    token = _token(body)
    svc.record_step(session, svc.callback_run(session, run.id, token), STEP, None, at)
    assert session.get(RobotRun, run.id).status == "running"
    return token


def test_a_cancelled_running_run_tells_its_console_to_stop(session: Session,
                                                           ready: RobotRun) -> None:  # noqa: F811
    _console_running(session, ready, NOW)
    device = principal(session, DEVICE)
    assert robot_console.heartbeat(session, device, ready.id, NOW).stop_run is False
    svc.cancel(session, principal(session, OPERATOR), ready.id, NOW)
    beat = robot_console.heartbeat(session, device, ready.id, NOW)
    assert beat.stop_run is True and beat.console.state == "busy"
    with pytest.raises(robot_console.RobotError) as other:          # not its run: 404
        robot_console.heartbeat(session, principal(session, OTHER), ready.id, NOW)
    assert other.value.status == 404


def test_the_heartbeat_route_says_stop_after_the_cancel_route(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        allow: None, grant) -> None:  # noqa: F811, ANN001
    """Through the routes, on the real clock: cancel 204, then the device's beat."""
    grant(DEVICE, "robot_console")
    grant(OTHER, "robot_console")
    use_provider(session, "uipath")
    run, body = svc.request_run(session, principal(session, OPERATOR),
                                robot_task(session, world["cases"]["RYD-001"]).id)
    assert body is None                                             # waits for a console
    token = _console_running(session, run, utc_now())
    r = api_client.post(f"/api/v1/robot-runs/{run.id}/cancel", headers=auth(OPERATOR))
    assert r.status_code == 204, r.text
    beat = api_client.post("/api/v1/rpa/console/heartbeat", json={"run_id": run.id},
                           headers=auth(DEVICE))
    assert beat.status_code == 200 and beat.json()["stop_run"] is True
    assert api_client.post("/api/v1/rpa/console/heartbeat", json={"run_id": run.id},
                           headers=auth(OTHER)).status_code == 404
    late = api_client.post(f"/rpa/runs/{run.id}/result", json={"status": "done", "output": {}},
                           headers={"Authorization": f"Bearer {token}"})
    assert late.status_code == 409
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "cancelled"
