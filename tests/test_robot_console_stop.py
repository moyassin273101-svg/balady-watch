"""The heartbeat's stop signal: a console is told to stop the run it holds once that run was
cancelled, failed or expired; never for a live run, another console's or another tenant's."""
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import RobotRun, Tenant, User
from app.services import audit, robot_console
from app.services import robots as svc
from app.services.access import load_principal as principal_of
from app.services.users import grant_role
from app.timeutil import utc_now

from .conftest import auth
from .test_robot_console import (  # noqa: F401 - fixtures
    DEVICE,
    NOW,
    OTHER,
    allow,
    ready,
    wall_clock,
)
from .test_robots import (  # noqa: F401 - fixtures
    OPERATOR,
    principal,
    storage,
    world,
)

pytestmark = pytest.mark.usefixtures("renewal_v2")
BEAT = "/api/v1/rpa/console/heartbeat"


def _reserve(session: Session, run: RobotRun, at: datetime = NOW) -> str:
    """The device reserves the run; returns the run's callback token. A test that then calls
    a route reserves at the real time: the route reads the real clock, and in a long suite a
    reservation dated at import time would already be released (the console start timeout)."""
    _, body = robot_console.reserve(session, principal(session, DEVICE), run.id, at)
    return str(json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"])


def _start(session: Session, run: RobotRun, token: str) -> None:
    """The robot's first callback: the run is `running`."""
    svc.record_step(session, svc.callback_run(session, run.id, token),
                    {"seq": 10, "name": "open_portal", "status": "success"}, None, NOW)


def _stop(session: Session, device: str, run_id: int | None) -> bool:
    return robot_console.heartbeat(session, principal(session, device), run_id, NOW).stop_run


def test_a_cancelled_run_tells_its_console_to_stop(
        api_client: TestClient, session: Session, wall_clock: None,  # noqa: F811
        ready: RobotRun) -> None:  # noqa: F811
    _reserve(session, ready, utc_now())
    live = api_client.post(BEAT, json={"run_id": ready.id}, headers=auth(DEVICE))
    assert live.status_code == 200 and live.json()["stop_run"] is False
    svc.cancel(session, principal(session, OPERATOR), ready.id, utc_now())
    r = api_client.post(BEAT, json={"run_id": ready.id}, headers=auth(DEVICE))
    assert r.status_code == 200, r.text
    assert r.json()["stop_run"] is True and r.json()["state"] == "busy"
    idle = api_client.post(BEAT, json={}, headers=auth(DEVICE))        # stopped: idle again
    assert idle.json() == {**idle.json(), "stop_run": False, "state": "idle"}


def test_a_live_run_is_never_stopped(session: Session, ready: RobotRun) -> None:  # noqa: F811
    assert _stop(session, DEVICE, None) is False                     # idle
    token = _reserve(session, ready)
    assert _stop(session, DEVICE, ready.id) is False                 # reserved, ready
    _start(session, ready, token)
    assert session.get(RobotRun, ready.id).status == "running"
    assert _stop(session, DEVICE, ready.id) is False                 # running
    assert session.get(RobotRun, ready.id).last_heartbeat_at == NOW


def test_the_services_answer_carries_the_console_row(session: Session,
                                                     ready: RobotRun) -> None:  # noqa: F811
    """heartbeat() returns a Beat, not the console row: its one caller, the route, reads
    the row through `.console` (review round 2)."""
    beat = robot_console.heartbeat(session, principal(session, DEVICE), None, NOW)
    assert isinstance(beat, robot_console.Beat) and beat.stop_run is False
    assert (beat.console.state, beat.console.last_seen_at) == ("idle", NOW)
    _reserve(session, ready)
    busy = robot_console.heartbeat(session, principal(session, DEVICE), ready.id, NOW)
    assert busy.console.id == beat.console.id and busy.console.state == "busy"


def test_a_run_that_succeeded_is_not_stopped(session: Session,
                                             ready: RobotRun) -> None:  # noqa: F811
    _start(session, ready, _reserve(session, ready))
    svc.finish_run(session, session.get(RobotRun, ready.id), "done", None, None, NOW)
    session.commit()
    later = NOW + timedelta(seconds=30)
    beat = robot_console.heartbeat(session, principal(session, DEVICE), ready.id, later)
    assert beat.stop_run is False
    assert session.get(RobotRun, ready.id).last_heartbeat_at == NOW    # finished: not moved


def test_a_failed_run_tells_its_console_to_stop(session: Session,
                                                ready: RobotRun) -> None:  # noqa: F811
    """A running run the sweep timed out (no callbacks) is over: the process must end."""
    _start(session, ready, _reserve(session, ready))
    later = NOW + svc.rpa_settings().stale + timedelta(seconds=1)
    beat = robot_console.heartbeat(session, principal(session, DEVICE), ready.id, later)
    run = session.get(RobotRun, ready.id)
    assert (run.status, run.error_code) == ("failed", "LOCK_TIMEOUT")
    assert beat.stop_run is True
    assert run.last_heartbeat_at == NOW                # a finished run's beat is not moved


def test_another_consoles_cancelled_run_is_404_never_stop(
        api_client: TestClient, session: Session, wall_clock: None,  # noqa: F811
        ready: RobotRun) -> None:  # noqa: F811
    _reserve(session, ready, utc_now())
    svc.cancel(session, principal(session, OPERATOR), ready.id, utc_now())
    r = api_client.post(BEAT, json={"run_id": ready.id}, headers=auth(OTHER))
    assert r.status_code == 404 and "stop_run" not in r.json()
    with pytest.raises(robot_console.RobotError) as e:
        _stop(session, OTHER, ready.id)
    assert e.value.status == 404


def test_another_tenants_cancelled_run_is_404_never_stop(session: Session,
                                                         ready: RobotRun) -> None:  # noqa: F811
    _reserve(session, ready)
    svc.cancel(session, principal(session, OPERATOR), ready.id, NOW)
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.flush()
    user = User(tenant_id="other-co", email="robot.pc@other.test", is_active=True)
    session.add(user)
    session.flush()
    grant_role(session, "other-co", user.id, "robot_console", "global", None, audit.SYSTEM)
    session.commit()
    stranger = principal_of(session, user)
    assert stranger.can("rpa_console", "report")
    with pytest.raises(robot_console.RobotError) as e:
        robot_console.heartbeat(session, stranger, ready.id, NOW)
    assert e.value.status == 404


def test_people_without_the_console_role_get_no_stop_signal(
        api_client: TestClient, ready: RobotRun) -> None:  # noqa: F811
    assert api_client.post(BEAT, json={"run_id": ready.id}).status_code == 401
    assert api_client.post(BEAT, json={"run_id": ready.id},
                           headers=auth(OPERATOR)).status_code == 403
