"""One live launch of a robot process per portal account (owner, 2026-12-30): a run a tab or
a console already launched is never launched again, whatever the web's Web Lock did; another
account, a finished run and another tenant are not in the way."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import AuditLog, PortalAccount, RobotDefinition, RobotRun, Tenant, User
from app.services import audit, robot_console, robot_guards
from app.services import robots as svc
from app.services.access import load_principal
from app.services.users import grant_role
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .conftest import auth
from .test_robots import (  # noqa: F401 - fixtures
    OPERATOR,
    T0,
    principal,
    robot_task,
    storage,
    use_provider,
    world,
)

pytestmark = pytest.mark.usefixtures("renewal_v2")
DEVICE = "robot.pc1@deraah.test"
PROCESS = "Balady_License"


@pytest.fixture
def console_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """The process is a console's: the run button leaves the run ready and unlaunched."""
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", PROCESS)


def _request(session: Session, world: dict, branch: str = "RYD-001",  # noqa: F811
             at: datetime = T0) -> RobotRun:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"][branch])
    return svc.request_run(session, principal(session, OPERATOR), task.id, at)[0]


def _refused(session: Session, run: RobotRun, at: datetime = T0) -> svc.RobotError:
    with pytest.raises(svc.RobotError) as refused:
        svc.launch(session, principal(session, OPERATOR), run.id, at)
    return refused.value


def _is_duplicate(error: svc.RobotError, live: RobotRun) -> bool:
    return (error.status, error.code, error.run_id, error.message) == (
        409, robot_guards.LIVE_CODE, live.id, robot_guards.LIVE_AR)


def test_a_run_launched_by_the_run_button_is_not_launched_again(session: Session,
                                                                world: dict) -> None:  # noqa: F811
    """The second tab's «تشغيل على جهازي»: refused, and the first tab's tokens still work."""
    run = _request(session, world)
    held = (run.launched_at, run.callback_token_hash, run.launch_token_hash)
    assert run.status == "ready" and all(held)
    assert _is_duplicate(_refused(session, run), run)
    session.expire_all()
    run = session.get(RobotRun, run.id)
    assert (run.launched_at, run.callback_token_hash, run.launch_token_hash) == held
    assert session.query(AuditLog).filter_by(action="robot_run.launch").count() == 0


@pytest.mark.usefixtures("console_process")
def test_of_two_launches_of_a_ready_run_only_the_first_is_granted(session: Session,
                                                                  world: dict) -> None:  # noqa: F811
    run = _request(session, world)
    assert run.launched_at is None
    _, body = svc.launch(session, principal(session, OPERATOR), run.id, T0)
    held = session.get(RobotRun, run.id).callback_token_hash
    assert body["process_name"] == PROCESS and held
    assert _is_duplicate(_refused(session, run), run)
    session.expire_all()
    assert session.get(RobotRun, run.id).callback_token_hash == held
    assert session.query(AuditLog).filter_by(action="robot_run.launch").count() == 1


def test_a_running_run_is_not_launched_again(session: Session, world: dict) -> None:  # noqa: F811
    run = _request(session, world)
    svc.touch_run(session, run, T0)             # the robot's first callback
    session.commit()
    assert run.status == "running"
    assert _is_duplicate(_refused(session, run), run)


@pytest.mark.usefixtures("console_process")
def test_a_run_a_console_started_is_not_launched_from_a_browser(session: Session, world: dict,  # noqa: F811
                                                                grant) -> None:  # noqa: ANN001
    grant(DEVICE, "robot_console")
    run = _request(session, world)
    robot_console.reserve(session, principal(session, DEVICE), run.id, T0)
    assert _is_duplicate(_refused(session, run), run)


def test_a_queued_run_of_the_same_process_is_refused_with_the_live_run(session: Session,
                                                                       world: dict) -> None:  # noqa: F811
    live = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    assert (live.status, waiting.status) == ("ready", "queued")
    assert _is_duplicate(_refused(session, waiting), live)
    session.expire_all()
    waiting = session.get(RobotRun, waiting.id)
    assert (waiting.status, waiting.launched_at, waiting.callback_token_hash) == (
        "queued", None, None)


def test_another_process_on_the_busy_account_only_waits_its_turn(session: Session,
                                                                 world: dict) -> None:  # noqa: F811
    """The account lock, as before: not ready, and not called a duplicate."""
    live = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    other = RobotDefinition(tenant_id=T, key="other_submit", display_name_ar="روبوت آخر",
                            uipath_process_name="Other_Process", action="submit_renewal",
                            mode="attended", provider="uipath", step_key="submit_renewal",
                            account_key="balady_main", is_active=False)
    session.add(other)
    session.flush()
    waiting.robot_definition_id = other.id
    session.commit()
    error = _refused(session, waiting)
    assert (error.status, error.code, error.run_id) == (409, None, waiting.id)
    assert error.message == robot_console.TAKEN_AR and live.status == "ready"


@pytest.mark.usefixtures("console_process")
def test_a_ready_run_nobody_launched_is_no_duplicate_for_a_queued_one(session: Session,
                                                                      world: dict) -> None:  # noqa: F811
    first = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    assert (first.launched_at, waiting.status) == (None, "queued")
    error = _refused(session, waiting)
    assert (error.status, error.code, error.message) == (409, None, robot_console.TAKEN_AR)


def test_the_same_process_on_another_account_is_launched(session: Session,
                                                         world: dict) -> None:  # noqa: F811
    live = _request(session, world)
    account = PortalAccount(tenant_id=T, key="balady_second", display_name_ar="حساب ثانٍ",
                            portal="balady", credential_asset="BW_Second",
                            robot_operator_user_id=world["operator"])
    robot = RobotDefinition(tenant_id=T, key="second_status", display_name_ar="متابعة",
                            uipath_process_name=PROCESS, action="lift_suspension",
                            mode="attended", provider="uipath", step_key="submit_renewal",
                            account_key="balady_second")
    session.add_all([account, robot])
    session.flush()
    task = robot_task(session, world["cases"]["RYD-002"])
    run = RobotRun(tenant_id=T, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=robot.id, portal_account_id=account.id,
                   action=robot.action, mode="attended", provider="uipath",
                   requested_by=world["operator"], status="ready", created_at=T0, ready_at=T0)
    session.add(run)
    session.commit()
    assert robot_guards.live_launch(session, run) is None
    _, body = svc.launch(session, principal(session, OPERATOR), run.id, T0)
    assert body["process_name"] == PROCESS and run.launched_at == T0
    assert robot_guards.live_launch(session, run).id == run.id
    assert robot_guards.live_launch(session, live).id == live.id


def test_the_next_run_is_launched_once_the_live_one_is_over(session: Session,
                                                            world: dict) -> None:  # noqa: F811
    """A promoted run waits without tokens: its one launch is granted, a second is not."""
    op = principal(session, OPERATOR)
    live = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    svc.cancel(session, op, live.id, T0)
    session.refresh(waiting)
    assert (waiting.status, waiting.launched_at) == ("ready", None)
    _, body = svc.launch(session, op, waiting.id, T0)
    assert body["launch_token"]
    assert _is_duplicate(_refused(session, waiting), waiting)


def test_a_finished_run_is_only_not_ready_whatever_runs_on_its_account(
        session: Session, world: dict) -> None:  # noqa: F811
    """A stale tab's launch of an old run: this run is not ready; the live one is not named."""
    op = principal(session, OPERATOR)
    old = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    svc.cancel(session, op, old.id, T0)
    svc.launch(session, op, waiting.id, T0)             # the same process, live now
    session.refresh(old)
    assert old.status == "cancelled" and robot_guards.live_launch(session, old).id == waiting.id
    error = _refused(session, old)
    assert (error.status, error.code, error.run_id, error.message) == (
        409, None, old.id, robot_console.TAKEN_AR)


def test_a_released_reservation_may_be_launched(session: Session, world: dict,  # noqa: F811
                                                grant, console_process: None) -> None:  # noqa: ANN001
    """The console did not start its run in time: the run is ready again, for one owner."""
    grant(DEVICE, "robot_console")
    run = _request(session, world)
    robot_console.reserve(session, principal(session, DEVICE), run.id, T0)
    later = T0 + robot_console.timedelta(seconds=robot_console.settings().start_seconds + 1)
    _, body = svc.launch(session, principal(session, OPERATOR), run.id, later)
    assert body["launch_token"] and session.get(RobotRun, run.id).console_id is None


def test_the_api_answers_409_with_the_code_and_the_live_run(
        api_client: TestClient, session: Session, world: dict,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_START_TIMEOUT_MINUTES", "100000")   # the route reads the clock
    monkeypatch.setenv("RPA_HEARTBEAT_TIMEOUT_SECONDS", "100000")
    run = _request(session, world, at=utc_now())
    r = api_client.post(f"/api/v1/robot-runs/{run.id}/launch", headers=auth(OPERATOR))
    assert r.status_code == 409 and r.headers["X-Run-Id"] == str(run.id)
    assert r.json() == {"detail": robot_guards.LIVE_AR, "code": "run_already_live"}
    session.expire_all()
    assert session.get(RobotRun, run.id).status == "ready"


def test_another_tenants_live_run_is_not_in_the_way_and_is_never_shown(session: Session,
                                                                       world: dict) -> None:  # noqa: F811
    """The same process name and account key in another tenant: its live run neither blocks
    this tenant's launch nor is named in a refusal; its operator gets 404 for our run."""
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.flush()
    user = User(tenant_id="other-co", email="op@other.test", is_active=True)
    account = PortalAccount(tenant_id="other-co", key="balady_main", display_name_ar="بلدي",
                            portal="balady", credential_asset="BW_Other")
    robot = RobotDefinition(tenant_id="other-co", key="balady_submit_renewal",
                            display_name_ar="تقديم", uipath_process_name=PROCESS,
                            action="submit_renewal", mode="attended", provider="uipath",
                            step_key="submit_renewal", account_key="balady_main")
    session.add_all([user, account, robot])
    session.flush()
    grant_role(session, "other-co", user.id, "robot_operator", "global", None, audit.SYSTEM)
    account.robot_operator_user_id = user.id
    foreign = RobotRun(tenant_id="other-co", case_id=9001, task_id=9001,
                       robot_definition_id=robot.id, portal_account_id=account.id,
                       action="submit_renewal", mode="attended", provider="uipath",
                       status="running", created_at=T0, ready_at=T0, launched_at=T0,
                       started_at=T0, last_heartbeat_at=T0, last_callback_at=T0)
    session.add(foreign)
    session.commit()

    op = principal(session, OPERATOR)
    live = _request(session, world)                     # launched while the other's runs
    waiting = _request(session, world, "RYD-002")
    assert live.launched_at == T0 and robot_guards.live_launch(session, waiting).id == live.id
    svc.cancel(session, op, live.id, T0)
    session.refresh(waiting)
    assert robot_guards.live_launch(session, waiting) is None      # not the other tenant's
    svc.launch(session, op, waiting.id, T0)
    assert robot_guards.live_launch(session, foreign).id == foreign.id

    stranger = load_principal(session, user)
    assert stranger.can("robots", "run")
    with pytest.raises(svc.RobotError) as e:
        svc.launch(session, stranger, waiting.id, T0)
    assert (e.value.status, e.value.code, e.value.run_id) == (404, None, None)
    session.expire_all()
    assert session.get(RobotRun, foreign.id).status == "running"


def test_a_run_that_ended_behind_the_callers_read_is_only_not_ready(session: Session,
                                                                    world: dict) -> None:  # noqa: F811
    """The narrow race: the requested run ended after the caller read it and before the
    claim was lost. Its current state decides the reason, not the stale one."""
    live = _request(session, world)
    waiting = _request(session, world, "RYD-002")
    assert (live.status, waiting.status) == ("ready", "queued")     # read, as launch() does
    session.execute(update(RobotRun).where(RobotRun.id == waiting.id)
                    .values(status="cancelled").execution_options(synchronize_session=False))
    assert waiting.__dict__["status"] == "queued"                   # the stale read
    error = robot_guards.launch_refusal(session, waiting)
    assert (error.status, error.code, error.run_id, error.message) == (
        409, None, waiting.id, robot_console.TAKEN_AR)
