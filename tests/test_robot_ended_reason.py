"""Why a run is over, told to the device that runs its robot: the tab heartbeat's 409 `code`
(run_cancelled, run_completed, run_failed, run_expired) and the console heartbeat's
`ended_reason`. A cancellation asks the device to stop; a normal finish does not."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.errors import ERROR_CODES
from app.models import ACTIVE_RUN_STATUSES, RUN_STATUSES, PortalAccount, RobotRun, Tenant, User
from app.services import audit, robot_console
from app.services import robots as svc
from app.services.access import load_principal as principal_of
from app.services.robot_errors import ENDED_REASONS, ended_code, ended_reason
from app.services.users import grant_role
from app.timeutil import utc_now

from .conftest import auth
from .test_robot_cancel_running import (  # noqa: F401 - fixture (no_console) and helpers
    _console_running,
    _running,
    no_console,
)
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
BEAT = "/api/v1/rpa/console/heartbeat"


def _tab(run_id: int) -> str:
    return f"/api/v1/robot-runs/{run_id}/heartbeat"


def test_every_final_status_has_a_reason_and_a_code() -> None:
    final = set(RUN_STATUSES) - set(ACTIVE_RUN_STATUSES)
    assert set(ENDED_REASONS) == final
    assert sorted(ENDED_REASONS.values()) == ["cancelled", "completed", "expired", "failed"]
    assert {ended_code(s) for s in final} <= set(ERROR_CODES)
    for live in ACTIVE_RUN_STATUSES:
        assert ended_reason(live) is None and ended_code(live) is None


# --- A run a browser tab launched ("run on my machine") -----------------------------------------


def test_a_run_cancelled_from_another_browser_tells_the_launching_tab_why(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        no_console: None) -> None:  # noqa: F811
    run, _ = _running(session, world, None)                 # the operator's tab runs the robot
    assert api_client.post(_tab(run.id), headers=auth(OPERATOR)).status_code == 204
    cancelled = api_client.post(f"/api/v1/robot-runs/{run.id}/cancel", headers=auth(MANAGER))
    assert cancelled.status_code == 204                     # the manager, somewhere else
    beat = api_client.post(_tab(run.id), headers=auth(OPERATOR))
    assert beat.status_code == 409, beat.text
    body = beat.json()
    assert set(body) == {"detail", "code"} and body["code"] == "run_cancelled"
    assert body["detail"].strip() and beat.headers["X-Run-Id"] == str(run.id)


def test_a_completed_run_says_completed_and_asks_for_no_stop(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        no_console: None) -> None:  # noqa: F811
    run, _ = _running(session, world, None)
    svc.finish_run(session, run, "done", None, None, utc_now())
    session.commit()
    beat = api_client.post(_tab(run.id), headers=auth(OPERATOR))
    assert beat.status_code == 409 and beat.json()["code"] == "run_completed"


@pytest.mark.parametrize(("status", "code"), [
    ("cancelled", "run_cancelled"), ("done", "run_completed"),
    ("failed", "run_failed"), ("expired", "run_expired")])
def test_the_tab_heartbeat_of_a_finished_run_carries_its_code(
        session: Session, world: dict, no_console: None,  # noqa: F811
        status: str, code: str) -> None:
    run, _ = _running(session, world)
    svc.finish_run(session, run, status, None, None, T0)
    session.commit()
    with pytest.raises(svc.RobotError) as e:
        svc.heartbeat(session, principal(session, OPERATOR), run.id, T0)
    assert (e.value.status, e.value.code, e.value.run_id) == (409, code, run.id)


def test_a_run_that_is_not_over_has_no_code(session: Session, world: dict,  # noqa: F811
                                            no_console: None) -> None:  # noqa: F811
    """Queued behind another run: not active for a tab, but not over either."""
    _running(session, world)
    op = principal(session, OPERATOR)
    queued, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-002"]).id, T0)
    assert queued.status == "queued"
    with pytest.raises(svc.RobotError) as e:
        svc.heartbeat(session, op, queued.id, T0)
    assert (e.value.status, e.value.code) == (409, None)


def test_only_the_runs_operator_learns_why_it_ended(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        no_console: None, grant) -> None:  # noqa: ANN001, F811
    """The reason follows the existing guards: 401, 403 (not the account's operator, also
    one with robots:run) and 404 (another tenant) answer as before, without a code."""
    run, _ = _running(session, world, None)
    svc.cancel(session, principal(session, MANAGER), run.id)
    assert api_client.post(_tab(run.id)).status_code == 401
    refused = api_client.post(_tab(run.id), headers=auth(MANAGER))      # no robots:run
    assert refused.status_code == 403 and "code" not in refused.json()
    grant("second.op@deraah.test", "robot_operator")
    other_op = api_client.post(_tab(run.id), headers=auth("second.op@deraah.test"))
    assert other_op.status_code == 403 and "code" not in other_op.json()

    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.flush()
    user = User(tenant_id="other-co", email="op@other.test", is_active=True)
    session.add(user)
    session.flush()
    grant_role(session, "other-co", user.id, "robot_operator", "global", None, audit.SYSTEM)
    session.commit()
    stranger = principal_of(session, user)
    assert stranger.can("robots", "run")
    with pytest.raises(svc.RobotError) as e:
        svc.heartbeat(session, stranger, run.id)
    assert (e.value.status, e.value.code) == (404, None)
    assert session.query(PortalAccount).filter_by(tenant_id="other-co").count() == 0


# --- A run a console holds ---------------------------------------------------------------------


def test_the_console_beat_carries_the_reason_next_to_stop_run(session: Session,
                                                              ready: RobotRun) -> None:  # noqa: F811
    device = principal(session, DEVICE)
    idle = robot_console.heartbeat(session, device, None, NOW)
    assert (idle.stop_run, idle.ended_reason) == (False, None)
    _console_running(session, ready, NOW)
    live = robot_console.heartbeat(session, device, ready.id, NOW)
    assert (live.stop_run, live.ended_reason) == (False, None)
    svc.cancel(session, principal(session, MANAGER), ready.id, NOW)      # another browser
    over = robot_console.heartbeat(session, device, ready.id, NOW)
    assert (over.stop_run, over.ended_reason) == (True, "cancelled")
    with pytest.raises(robot_console.RobotError) as other:               # not its run: 404
        robot_console.heartbeat(session, principal(session, OTHER), ready.id, NOW)
    assert (other.value.status, other.value.code) == (404, None)


@pytest.mark.parametrize(("status", "stop", "reason"), [
    ("done", False, "completed"), ("failed", True, "failed"), ("expired", True, "expired")])
def test_the_console_reason_of_each_end_and_stop_run_unchanged(
        session: Session, ready: RobotRun, status: str, stop: bool,  # noqa: F811
        reason: str) -> None:
    _console_running(session, ready, NOW)
    svc.finish_run(session, session.get(RobotRun, ready.id), status, None, None, NOW)
    session.commit()
    beat = robot_console.heartbeat(session, principal(session, DEVICE), ready.id, NOW)
    assert (beat.stop_run, beat.ended_reason) == (stop, reason)


def test_the_console_route_answers_ended_reason(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        allow: None, grant) -> None:  # noqa: ANN001, F811
    grant(DEVICE, "robot_console")
    use_provider(session, "uipath")
    run, _ = svc.request_run(session, principal(session, OPERATOR),
                             robot_task(session, world["cases"]["RYD-001"]).id)
    _console_running(session, run, utc_now())
    live = api_client.post(BEAT, json={"run_id": run.id}, headers=auth(DEVICE)).json()
    assert (live["stop_run"], live["ended_reason"]) == (False, None)
    assert api_client.post(BEAT, json={}, headers=auth(DEVICE)).json()["ended_reason"] is None
    svc.finish_run(session, session.get(RobotRun, run.id), "done", None, None, utc_now())
    session.commit()
    done = api_client.post(BEAT, json={"run_id": run.id}, headers=auth(DEVICE))
    assert done.status_code == 200, done.text
    assert (done.json()["stop_run"], done.json()["ended_reason"]) == (False, "completed")
