"""The robot console's local harness: the device user's role (set-console-operator) and one
ready run for a listening console (console-test-run), with its local-only guard."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from app.authz import permissions
from app.models import AuditLog, PortalAccount, RobotDefinition, RobotRun, User
from app.services import console_harness as harness
from app.services import robot_console
from app.services.access import load_principal
from app.services.console_harness import ConsoleHarnessError
from app.tenancy import DEFAULT_TENANT_ID as T

from .test_robots import (  # noqa: F401 - fixtures
    OPERATOR,
    principal,
    robot_task,
    storage,
    use_provider,
    world,
)

pytestmark = pytest.mark.usefixtures("renewal_v2")
DEVICE = "robot.pc1@deraah.test"
PROCESS = "Balady_License"
REMOTE = "postgresql+psycopg://balady:s3cret-pw@db.example.com:5432/balady"
UPGRADES: list[object] = []


@pytest.fixture(autouse=True)
def allow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", PROCESS)
    monkeypatch.setenv("RPA_START_TIMEOUT_MINUTES", "100000")


@pytest.fixture
def waiting(session: Session, world: dict) -> dict:  # noqa: F811
    """RYD-001 waits at the submission robot step, its robot on the uipath provider."""
    use_provider(session, "uipath")
    robot_task(session, world["cases"]["RYD-001"])
    return world


def actions(session: Session, prefix: str) -> list[tuple[str, str]]:
    session.expire_all()
    return [(r.action, r.actor) for r in session.query(AuditLog).order_by(AuditLog.id)
            if r.action.startswith(prefix)]


# --- set-console-operator ------------------------------------------------------------------


def test_the_device_user_gets_the_console_role_only_and_once(session: Session) -> None:
    user, granted = harness.set_console_operator(session, "Robot.PC1@Deraah.test")
    session.commit()
    assert granted and user.email == DEVICE
    me = load_principal(session, user)
    assert me.can("rpa_console", "listen") and me.can("rpa_console", "report")
    assert not me.can("cases", "read") and not me.can("robots", "run")
    assert permissions("robot_console") == ["rpa_console:listen", "rpa_console:report"]
    assert actions(session, "user") == [("user.create", "cli"), ("user_role.grant", "cli")]
    again, granted = harness.set_console_operator(session, DEVICE)
    assert again.id == user.id and not granted
    assert len(actions(session, "user_role")) == 1


def test_an_unknown_tenant_is_refused(session: Session) -> None:
    from app.services.tenants import UnknownTenantError
    with pytest.raises(UnknownTenantError):
        harness.set_console_operator(session, DEVICE, "no-such-co")
    assert session.query(User).count() == 0


# --- console-test-run: the guard -----------------------------------------------------------


@pytest.mark.parametrize("env", ["production", "staging"])
def test_outside_local_development_it_is_refused(session: Session, waiting: dict, env: str,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", env)
    with pytest.raises(ConsoleHarnessError, match="APP_ENV"):
        harness.create_test_run(session, PROCESS)
    assert session.query(RobotRun).count() == 0


def test_a_remote_database_is_refused_before_any_query() -> None:
    remote = Session(bind=create_engine(REMOTE))       # never connects: refused first
    with pytest.raises(ConsoleHarnessError, match="db.example.com") as caught:
        harness.create_test_run(remote, PROCESS)
    assert "s3cret-pw" not in str(caught.value)


def test_a_process_the_console_may_not_start_is_refused(session: Session, waiting: dict,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """The allow-list stays the server's config: the harness never adds to it."""
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Other_Process")
    with pytest.raises(ConsoleHarnessError, match="RPA_CONSOLE_PROCESSES=Balady_License"):
        harness.create_test_run(session, PROCESS)
    assert robot_console.settings().processes == ("Other_Process",)
    assert session.query(RobotRun).count() == 0


def test_the_masar_batch_process_has_no_run_button_run(session: Session, waiting: dict,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Balady_License,Masar_Clearance")
    with pytest.raises(ConsoleHarnessError, match="Masar_Clearance"):
        harness.create_test_run(session, "Masar_Clearance")
    assert session.query(RobotRun).count() == 0


# --- console-test-run: the run -------------------------------------------------------------


def test_one_ready_run_a_console_can_reserve(session: Session, waiting: dict, grant) -> None:  # noqa: ANN001
    made = harness.create_test_run(session, PROCESS)
    run = session.query(RobotRun).one()
    assert (made.run_id, made.status, made.action, made.branch, made.switched) == (
        run.id, "ready", "submit_renewal", "RYD-001", False)
    # as the run button leaves it: ready, no owner, no tokens
    assert run.launched_at is None and run.console_id is None
    assert run.callback_token_hash is None and run.launch_token_hash is None
    assert run.requested_by == waiting["operator"]
    assert robot_console.ready_runs(session, T) == [
        {"run_id": run.id, "action": "submit_renewal", "generation": 0}]
    assert actions(session, "robot_run") == [("robot_run.start", OPERATOR),
                                             ("robot_run.console_test", "cli")]
    grant(DEVICE, "robot_console")
    _, body = robot_console.reserve(session, principal(session, DEVICE), run.id)
    assert body["process_name"] == PROCESS and body["provider"] == "uipath"
    # the task has its run: the refusal names it and does not suggest a re-seed
    with pytest.raises(ConsoleHarnessError, match=f"رقم {run.id}") as busy:
        harness.create_test_run(session, PROCESS, branch="RYD-001")
    assert "demo-seed" not in str(busy.value)
    assert session.query(RobotRun).count() == 1


def test_a_mock_robot_is_switched_only_when_asked(session: Session, world: dict) -> None:  # noqa: F811
    robot_task(session, world["cases"]["RYD-001"])
    with pytest.raises(ConsoleHarnessError, match="--switch-provider"):
        harness.create_test_run(session, PROCESS)
    assert session.query(RobotRun).count() == 0
    assert {d.provider for d in session.query(RobotDefinition)} == {"mock"}
    made = harness.create_test_run(session, PROCESS, switch_provider=True)
    assert made.switched and made.status == "ready"
    switched = [d.key for d in session.query(RobotDefinition) if d.provider == "uipath"]
    assert switched == ["balady_submit_renewal"]
    assert actions(session, "robot_definition") == [("robot_definition.update", "cli")]


def test_no_open_step_and_no_operator_are_refused(session: Session, world: dict) -> None:  # noqa: F811
    use_provider(session, "uipath")
    with pytest.raises(ConsoleHarnessError, match="demo-seed"):
        harness.create_test_run(session, PROCESS, branch="NOPE-1")
    robot_task(session, world["cases"]["RYD-002"])
    for account in session.query(PortalAccount):
        account.robot_operator_user_id = None
    session.commit()
    with pytest.raises(ConsoleHarnessError, match="set-robot-operator"):
        harness.create_test_run(session, PROCESS, branch="RYD-002")
    assert session.query(RobotRun).count() == 0


# --- The CLI -------------------------------------------------------------------------------


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch, session_factory: sessionmaker) -> CliRunner:
    import cli_console
    monkeypatch.setattr(cli_console, "SessionLocal", session_factory)
    # the test schema is not Alembic's: the upgrade is stubbed and counted
    monkeypatch.setattr(cli_console, "init_db", lambda bind: UPGRADES.append(bind))
    UPGRADES.clear()
    return CliRunner()


def test_cli_set_console_operator(runner: CliRunner, session: Session) -> None:
    import cli
    made = runner.invoke(cli.cli, ["set-console-operator", DEVICE, "--tenant", T])
    assert made.exit_code == 0, made.output
    assert "robot_console" in made.output
    assert session.query(User).filter_by(email=DEVICE).count() == 1
    again = runner.invoke(cli.cli, ["set-console-operator", DEVICE])
    assert again.exit_code == 0 and "بالفعل" in again.output
    bad = runner.invoke(cli.cli, ["set-console-operator", DEVICE, "--tenant", "no-such-co"])
    assert bad.exit_code == 1


def test_cli_console_test_run_prints_the_run_and_the_env_line(
        runner: CliRunner, session: Session, waiting: dict) -> None:
    import cli
    made = runner.invoke(cli.cli, ["console-test-run", "--process", PROCESS,
                                   "--tenant", T, "--branch", "RYD-001"])
    assert made.exit_code == 0, made.output
    run = session.query(RobotRun).one()
    assert f"رقم {run.id}" in made.output and run.status == "ready"
    assert "RPA_CONSOLE_PROCESSES=Balady_License" in made.output


def test_cli_console_test_run_refuses_production(
        runner: CliRunner, session: Session, waiting: dict,
        monkeypatch: pytest.MonkeyPatch) -> None:
    import cli
    monkeypatch.setenv("APP_ENV", "production")
    refused = runner.invoke(cli.cli, ["console-test-run", "--process", PROCESS])
    assert refused.exit_code == 1 and "APP_ENV" in refused.output
    assert session.query(RobotRun).count() == 0 and UPGRADES == []


def test_cli_console_test_run_never_upgrades_a_remote_database(
        runner: CliRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    import cli
    import cli_console
    monkeypatch.setattr(cli_console, "SessionLocal", sessionmaker(bind=create_engine(REMOTE)))
    refused = runner.invoke(cli.cli, ["console-test-run", "--process", PROCESS])
    assert refused.exit_code == 1 and "db.example.com" in refused.output
    assert "s3cret-pw" not in refused.output and UPGRADES == []
