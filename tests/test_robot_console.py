"""The robot console MVP: config, the ready-runs stream, reserving a run (one device, once),
the heartbeat, a reservation released when not started, a silent device, tenant isolation."""
import asyncio
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.authz import permissions
from app.models import Alert, AuditLog, RobotConsole, RobotRun, Tenant, User
from app.services import audit, robot_console
from app.services import robots as svc
from app.services.access import load_principal as principal_of
from app.services.users import grant_role
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .conftest import auth
from .test_robots import (  # noqa: F401 - fixtures
    OPERATOR,
    principal,
    robot_task,
    storage,
    use_provider,
    world,
)

pytestmark = pytest.mark.usefixtures("renewal_v2")
NOW = utc_now()
DEVICE = "robot.pc1@deraah.test"
OTHER = "robot.pc2@deraah.test"


@pytest.fixture(autouse=True)
def allow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Balady_License")


@pytest.fixture
def wall_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """A route reads the real clock while `ready` is dated at import time: in a suite that
    runs longer than the start timeout the run would expire before the test reaches it."""
    monkeypatch.setenv("RPA_START_TIMEOUT_MINUTES", "100000")


@pytest.fixture
def ready(session: Session, world: dict, grant) -> RobotRun:  # noqa: F811, ANN001
    grant(DEVICE, "robot_console")
    grant(OTHER, "robot_console")
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    run, _ = svc.request_run(session, principal(session, OPERATOR), task.id, NOW)
    assert run.status == "ready"
    return run


def test_the_console_role_has_only_listen_and_report() -> None:
    assert permissions("robot_console") == ["rpa_console:listen", "rpa_console:report"]


def test_config_lists_the_configured_processes(api_client: TestClient, ready: RobotRun) -> None:
    r = api_client.get("/api/v1/rpa/console/config", headers=auth(DEVICE))
    assert r.status_code == 200 and r.json()["processes"] == ["Balady_License"]
    assert api_client.get("/api/v1/rpa/console/config",
                          headers=auth(OPERATOR)).status_code == 403


def test_ready_runs_lists_only_allowed_unreserved_runs(
        session: Session, ready: RobotRun, monkeypatch: pytest.MonkeyPatch) -> None:
    assert robot_console.ready_runs(session, T) == [
        {"run_id": ready.id, "action": "submit_renewal", "generation": 0}]
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Other_Process")
    assert robot_console.ready_runs(session, T) == []


def test_reserve_returns_the_runs_own_launch_block_once(
        api_client: TestClient, session: Session, wall_clock: None,
        ready: RobotRun) -> None:
    url = f"/api/v1/rpa/console/runs/{ready.id}/reserve"
    first = api_client.post(url, headers=auth(DEVICE))
    assert first.status_code == 200, first.text
    inputs = json.loads(first.json()["launch"]["input_arguments"]["in_BW_Input"])
    assert inputs["run_id"] == str(ready.id) and inputs["callback_token"]
    second = api_client.post(url, headers=auth(OTHER))         # one device wins
    assert second.status_code == 409 and second.headers["X-Run-Id"] == str(ready.id)
    session.expire_all()
    assert session.get(RobotRun, ready.id).console_id is not None
    assert session.query(AuditLog).filter_by(action="robot_run.reserve").count() == 1
    assert robot_console.ready_runs(session, T) == []


def test_two_reservations_through_the_service_one_wins(session: Session,
                                                       ready: RobotRun) -> None:
    robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    with pytest.raises(robot_console.RobotError) as lost:
        robot_console.reserve(session, principal(session, OTHER), ready.id, NOW)
    assert lost.value.status == 409


def test_an_action_outside_the_allow_list_is_refused_and_audited(
        api_client: TestClient, session: Session, ready: RobotRun,
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Other_Process")
    r = api_client.post(f"/api/v1/rpa/console/runs/{ready.id}/reserve", headers=auth(DEVICE))
    assert r.status_code == 403
    session.expire_all()
    assert session.get(RobotRun, ready.id).console_id is None
    row = session.query(AuditLog).filter_by(action="robot_run.reserve").one()
    assert row.outcome == "denied"


def test_another_tenants_run_is_404(session: Session,
                                    ready: RobotRun) -> None:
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
        robot_console.reserve(session, stranger, ready.id, NOW)
    assert e.value.status == 404
    with pytest.raises(robot_console.RobotError) as e:
        robot_console.heartbeat(session, stranger, ready.id, NOW)
    assert e.value.status == 404
    assert robot_console.ready_runs(session, "other-co") == []


def test_reserved_and_not_started_is_released_with_an_alert(session: Session,
                                                            ready: RobotRun) -> None:
    robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    svc.sweep(session, T, NOW + timedelta(seconds=60))
    session.expire_all()
    assert session.get(RobotRun, ready.id).console_id is not None      # not yet
    svc.sweep(session, T, NOW + timedelta(seconds=121))
    session.expire_all()
    run = session.get(RobotRun, ready.id)
    assert run.status == "ready" and run.console_id is None and run.callback_token_hash is None
    starts = session.query(Alert).filter(Alert.kind == "robot_console",
                                         Alert.topic.like("start:%"))
    assert starts.count() == 1
    assert session.query(AuditLog).filter_by(action="robot_run.release").one().outcome == "failed"
    svc.sweep(session, T, NOW + timedelta(seconds=200))               # no second alert
    assert starts.count() == 1
    # reserved again later: a new reservation may raise its own alert
    robot_console.reserve(session, principal(session, OTHER), ready.id, NOW + timedelta(seconds=300))
    assert session.get(RobotRun, ready.id).reservations == 2


def test_the_first_callback_starts_a_reserved_run(api_client: TestClient, session: Session,
                                                  wall_clock: None, ready: RobotRun) -> None:
    body = api_client.post(f"/api/v1/rpa/console/runs/{ready.id}/reserve",
                           headers=auth(DEVICE)).json()
    token = json.loads(body["launch"]["input_arguments"]["in_BW_Input"])["callback_token"]
    meta = json.dumps({"seq": 10, "name": "open_portal", "status": "success"})
    r = api_client.post(f"/rpa/runs/{ready.id}/steps", data={"meta": meta},
                        headers={"Authorization": f"Bearer {token}"})
    assert r.status_code in (200, 201), r.text
    session.expire_all()
    assert session.get(RobotRun, ready.id).status == "running"
    assert session.query(AuditLog).filter_by(action="robot_run.start").count() == 1


def test_heartbeat_and_a_silent_device_alerts_once(api_client: TestClient, session: Session,
                                                   ready: RobotRun) -> None:
    r = api_client.post("/api/v1/rpa/console/heartbeat", json={}, headers=auth(DEVICE))
    assert r.status_code == 200 and r.json()["state"] == "idle"
    console = session.query(RobotConsole).one()
    later = console.last_seen_at + timedelta(seconds=91)
    svc.sweep(session, T, later)
    svc.sweep(session, T, later + timedelta(seconds=60))
    session.expire_all()
    assert session.query(RobotConsole).one().state == "offline"
    assert session.query(Alert).filter_by(kind="robot_console").count() == 1


def test_heartbeat_with_a_run_this_device_did_not_reserve_is_404(
        api_client: TestClient, ready: RobotRun) -> None:
    r = api_client.post("/api/v1/rpa/console/heartbeat", json={"run_id": ready.id},
                        headers=auth(DEVICE))
    assert r.status_code == 404


def test_people_without_the_console_role_are_refused(api_client: TestClient,
                                                     ready: RobotRun) -> None:
    assert api_client.post(f"/api/v1/rpa/console/runs/{ready.id}/reserve").status_code == 401
    assert api_client.post(f"/api/v1/rpa/console/runs/{ready.id}/reserve",
                           headers=auth(OPERATOR)).status_code == 403


def test_a_ready_run_for_a_console_does_not_fail_without_a_tab(session: Session,
                                                               ready: RobotRun) -> None:
    svc.sweep(session, T, NOW + timedelta(minutes=5))     # past the tab's 60 s
    session.expire_all()
    assert session.get(RobotRun, ready.id).status == "ready"
    svc.sweep(session, T, NOW + timedelta(minutes=11))    # the start timeout still applies
    session.expire_all()
    assert session.get(RobotRun, ready.id).status == "expired"


def test_a_stale_sweep_never_clears_a_newer_reservation(session: Session,
                                                        ready: RobotRun) -> None:
    robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    old = session.get(RobotRun, ready.id)
    stale = (old.console_id, old.reserved_at)
    svc.sweep(session, T, NOW + timedelta(seconds=121))               # released
    robot_console.reserve(session, principal(session, OTHER), ready.id,
                          NOW + timedelta(seconds=130))               # reserved again
    assert robot_console._release(session, ready.id, *stale) is False  # what sweep B read
    session.expire_all()
    fresh = session.get(RobotRun, ready.id)
    assert fresh.console_id is not None and fresh.callback_token_hash is not None


def test_a_late_heartbeat_is_not_overwritten_with_offline(
        api_client: TestClient, session: Session, ready: RobotRun,
        monkeypatch: pytest.MonkeyPatch) -> None:
    api_client.post("/api/v1/rpa/console/heartbeat", json={}, headers=auth(DEVICE))
    console = session.query(RobotConsole).one()
    later = console.last_seen_at + timedelta(seconds=91)
    real = session.scalars

    def heartbeat_in_between(stmt, *a, **k):  # noqa: ANN001, ANN002, ANN003, ANN202
        rows = real(stmt, *a, **k)
        if "robot_consoles" in str(stmt):
            session.execute(RobotConsole.__table__.update().values(last_seen_at=later))
        return rows
    monkeypatch.setattr(session, "scalars", heartbeat_in_between)
    robot_console.sweep(session, T, later)
    monkeypatch.undo()
    session.expire_all()
    assert session.query(RobotConsole).one().state == "idle"
    assert session.query(Alert).filter_by(kind="robot_console").count() == 0


def test_two_first_calls_make_one_console_row(session: Session, ready: RobotRun) -> None:
    me = principal(session, DEVICE)
    first_id = robot_console.console_of(session, me, NOW).id
    session.commit()
    session.expunge_all()
    real = session.scalars
    calls = {"n": 0}

    def miss_once(stmt, *a, **k):  # noqa: ANN001, ANN002, ANN003, ANN202
        calls["n"] += 1
        if calls["n"] == 1:                       # the other request has not committed yet
            return real(stmt.where(RobotConsole.id == -1), *a, **k)
        return real(stmt, *a, **k)
    import pytest as _pt
    with _pt.MonkeyPatch.context() as m:
        m.setattr(session, "scalars", miss_once)
        row = robot_console.console_of(session, me, NOW)
    assert row.id == first_id and session.query(RobotConsole).count() == 1

def test_an_operator_cannot_launch_a_run_a_console_holds(session: Session,
                                                         ready: RobotRun) -> None:
    """The console's tokens stay valid: the launch is refused as a duplicate."""
    robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    held = session.get(RobotRun, ready.id).callback_token_hash
    with pytest.raises(svc.RobotError) as refused:
        svc.launch(session, principal(session, OPERATOR), ready.id, NOW)
    assert (refused.value.status, refused.value.code) == (409, "run_already_live")
    session.expire_all()
    assert session.get(RobotRun, ready.id).callback_token_hash == held


def test_a_console_made_by_a_refused_reserve_still_goes_offline(
        session: Session, ready: RobotRun, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Other_Process")
    with pytest.raises(robot_console.RobotError):
        robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    console = session.query(RobotConsole).one()
    assert console.last_seen_at == NOW
    svc.sweep(session, T, NOW + timedelta(seconds=91))
    session.expire_all()
    assert session.query(RobotConsole).one().state == "offline"


def test_the_stream_sends_nothing_after_the_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two ready runs; the token expires while the first event is being sent."""
    from api import rpa_console as routes
    runs = [{"run_id": 1, "action": "submit_renewal", "generation": 0},
            {"run_id": 2, "action": "submit_renewal", "generation": 0}]
    monkeypatch.setattr(routes, "_ready", lambda factory, tid: runs)
    clock = [0.0]

    async def read() -> list[str]:
        got: list[str] = []
        async for chunk in routes._events(None, None, T, 10.0,  # type: ignore[arg-type]
                                          clock=lambda: clock[0]):
            got.append(chunk)
            clock[0] = 11.0
        return got

    events = asyncio.run(read())
    assert len(events) == 1 and '"run_id":1' in events[0]

def test_the_run_button_gives_a_consoles_run_no_tokens(session: Session, world: dict,  # noqa: F811
                                                       ready: RobotRun) -> None:
    """One owner, first come: the run waits, ready, for a reserve or a browser launch."""
    assert ready.launched_at is None and ready.callback_token_hash is None


def test_a_console_cannot_reserve_a_run_the_operator_launched(session: Session,
                                                              ready: RobotRun) -> None:
    """The operator's tokens stay valid (review round 3): first come, in both directions."""
    svc.launch(session, principal(session, OPERATOR), ready.id, NOW)
    held = session.get(RobotRun, ready.id).callback_token_hash
    assert held and robot_console.ready_runs(session, T) == []
    with pytest.raises(robot_console.RobotError) as refused:
        robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    assert refused.value.status == 409 and refused.value.message == robot_console.TAKEN_AR
    session.expire_all()
    run = session.get(RobotRun, ready.id)
    assert run.callback_token_hash == held and run.console_id is None
    with pytest.raises(svc.RobotError) as again:                 # nor its owner a second time
        svc.launch(session, principal(session, OPERATOR), ready.id, NOW)
    assert (again.value.status, again.value.code) == (409, "run_already_live")
    session.expire_all()
    assert session.get(RobotRun, ready.id).callback_token_hash == held


def test_a_callback_locks_the_run_row_before_the_token_check(session: Session,
                                                             ready: RobotRun) -> None:
    """A release or a new reservation waits for the callback's write (review round 3)."""
    _, body = robot_console.reserve(session, principal(session, DEVICE), ready.id, NOW)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    locked: list[bool] = []

    @event.listens_for(session, "do_orm_execute")
    def seen(state) -> None:  # noqa: ANN001
        if state.is_select and getattr(state.statement, "_for_update_arg", None) is not None:
            locked.append(True)

    assert svc.callback_run(session, ready.id, token).id == ready.id
    event.remove(session, "do_orm_execute", seen)
    assert locked == [True]
