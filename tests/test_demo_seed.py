"""`python cli.py demo-seed` (app/services/demo.py): staged cases, idempotent, refused in
production, over real data and on a database that is not local; the CLI shows the target and
needs --yes."""
from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from app.models import (
    AgentStep,
    Asset,
    Branch,
    Case,
    Company,
    Notification,
    RobotDefinition,
    RobotRun,
    Task,
    User,
    UserRole,
)
from app.runtime import ProductionRefusedError
from app.services import demo
from app.services.access import load_principal
from app.services.cases import get_case
from app.services.demo import DemoError, demo_seed
from app.services.robot_views import annotate_robot_tasks
from app.services.storage import MemoryStorage, set_storage
from app.timeutil import riyadh_date


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


def _counts(session: Session) -> dict[str, int]:
    models = (Branch, Asset, Case, Task, User, UserRole, RobotRun, AgentStep, Notification)
    return {m.__tablename__: session.scalar(select(func.count()).select_from(m))
            for m in models}


def _open_task(session: Session, case_id: int) -> Task:
    return session.scalars(select(Task).where(Task.case_id == case_id)
                           .order_by(Task.id.desc())).first()


@pytest.mark.parametrize("now", [None, datetime(2026, 12, 8, 22, 30)],
                         ids=["now", "after-midnight-in-riyadh"])
def test_the_demo_cases_are_at_their_stages(session: Session, now: datetime | None) -> None:
    """Also at 01:30 in Riyadh (22:30 UTC the day before): days are counted from the Riyadh
    date, so the case opened at 90 days is at 90 days."""
    staged = demo_seed(session, now=now)
    assert set(staged) == set(demo.STAGES)
    new = session.get(Case, staged["RYD-003"])
    assert [(t.step.key, t.state) for t in new.tasks] == [("submit_renewal", "pending")]
    assert new.asset.days_left(riyadh_date(new.opened_at)) == 90
    paying = _open_task(session, staged["BRD-006"])
    assert (paying.step.key, paying.state, paying.assignee.email) == (
        "pay_sadad", "assigned", "accountant@deraah.test")
    assert paying.case.asset.status == "in_renewal"        # the robot submitted it
    late = _open_task(session, staged["RYD-001"])
    assert (late.step.key, late.state, late.assignee.email) == (
        "approve_fees", "escalated", "licensing.manager@deraah.test")
    assert late.case.asset.status == "in_renewal"           # the dashboard's «قيد التجديد»
    closed = session.get(Case, staged["JBL-003"])
    assert closed.state == "closed" and closed.asset.days_left(riyadh_date(closed.closed_at)) == 365
    handed = session.scalars(select(Task).where(Task.case_id == staged["JED-014"])).one()
    assert handed.check_result["handoff"] and "الدفاع المدني" in handed.check_result["reason"]
    assert handed.step.key == "submit_renewal" and handed.case.asset.status == "active"
    assert session.scalars(select(RobotRun).where(RobotRun.case_id == handed.case_id)).all() == []
    officer = session.scalars(select(User).where(User.email == demo.OFFICER)).one()
    assert officer.display_name == demo.NAMES[demo.OFFICER]

V5_ONLY = ("read_nafath_status", "attach_documents")


def test_the_robot_operator_has_a_run_button_right_after_seeding(session: Session) -> None:
    """Demo blocker 2026-12-15: the operator signed in and found nothing to run."""
    staged = demo_seed(session)
    waiting = _open_task(session, staged["HAS-002"])
    assert (waiting.step.key, waiting.step.type, waiting.state) == (
        "submit_renewal", "robot", "pending")
    robots = session.scalars(select(RobotDefinition).where(           # the renewal's four
        RobotDefinition.key.not_in([link[2] for link in demo.SITUATION_LINKS]),
        RobotDefinition.action.not_in(V5_ONLY))).all()    # v5's two are seeded inactive
    assert len(robots) == 4 and all(r.is_active and r.provider == "mock" and
                                    r.uipath_process_name == "Balady_License" for r in robots)
    operator = session.scalars(select(User).where(
        User.email == "robot.operator@deraah.test")).one()
    principal = load_principal(session, operator)
    detail = annotate_robot_tasks(session, principal, get_case(
        session, staged["HAS-002"], None, tenant_id=waiting.tenant_id))
    assert [t["id"] for t in detail["timeline"] if t["can_run_robot"]] == [waiting.id]
    manager = session.scalars(select(User).where(
        User.email == "licensing.manager@deraah.test")).one()
    seen = annotate_robot_tasks(session, load_principal(session, manager), get_case(
        session, staged["HAS-002"], None, tenant_id=waiting.tenant_id))
    assert not any(t["can_run_robot"] for t in seen["timeline"])      # the operator only


def test_running_it_twice_gives_the_same_demo(session_factory) -> None:
    with session_factory() as s:
        first = demo_seed(s)
    with session_factory() as s:
        before = _counts(s)
    with session_factory() as s:
        assert demo_seed(s) == first
    with session_factory() as s:
        assert _counts(s) == before


def test_production_is_refused(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    session.add(Company(tenant_id="deraah", name=demo.DEMO_COMPANY))
    session.commit()
    with pytest.raises(ProductionRefusedError, match="الإنتاج"):
        demo_seed(session)
    assert session.scalars(select(Company.name)).all() == [demo.DEMO_COMPANY]


def test_real_data_is_never_wiped(session: Session) -> None:
    session.add(Company(tenant_id="deraah", name="شركة حقيقية"))
    session.commit()
    with pytest.raises(DemoError, match="لم يُحذف شيء"):
        demo_seed(session)
    assert session.scalars(select(Company.name)).all() == ["شركة حقيقية"]


def test_a_real_users_sign_in_is_never_wiped(session: Session) -> None:
    session.add(User(tenant_id="deraah", email="someone@company.example"))
    session.commit()
    with pytest.raises(DemoError, match="someone@company.example"):
        demo_seed(session)
    assert session.scalars(select(User.email)).all() == ["someone@company.example"]


REMOTE = "postgresql+psycopg://balady:s3cret-pw@db.example.com:5432/balady"


@pytest.mark.parametrize(("url", "local"), [
    ("sqlite://", True),
    ("sqlite:///balady_watch.db", True),
    ("sqlite:///C:/data/balady.db", True),
    ("postgresql+psycopg://balady:pw@127.0.0.1:5432/balady", True),
    ("postgresql+psycopg://balady:pw@LOCALHOST/balady", True),
    ("sqlite://///fileserver/share/balady.db", False),            # a network share
    (REMOTE, False),
    ("postgresql+psycopg://balady:pw@10.0.0.5/balady", False),
    ("postgresql+psycopg://balady:pw@/balady", False),            # no host: a socket or libpq env
    ("postgresql+psycopg://balady:pw@127.0.0.1/balady?host=db.example.com", False),
    ("postgresql+psycopg://balady:pw@localhost/balady?hostaddr=10.0.0.5", False),
])
def test_only_a_local_database_is_a_target(url: str, local: bool) -> None:
    assert demo._is_local(make_url(url)) is local


def test_a_remote_database_is_refused_without_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """No APP_ENV at all: the host alone refuses it, before any query or drop; the message
    names the database without its password."""
    monkeypatch.delenv("APP_ENV", raising=False)
    remote = Session(bind=create_engine(REMOTE))      # never connects: refused first
    with pytest.raises(DemoError, match="db.example.com") as caught:
        demo_seed(remote)
    assert "s3cret-pw" not in str(caught.value) and "لم يُحذف شيء" in str(caught.value)


def _cli(monkeypatch: pytest.MonkeyPatch, url: str, *args: str,
         stopped: int | None = 0, order: list[str] | None = None) -> tuple[object, list[int]]:
    """demo-seed with the seed, its checks and Temporal stubbed (no database, no network).
    `stopped`: what stop_case_workflows answers (None = Temporal unreachable)."""
    import cli
    import cli_demo
    called: list[int] = []
    steps = order if order is not None else []
    monkeypatch.setattr(cli_demo, "SessionLocal", sessionmaker(bind=create_engine(url)))
    monkeypatch.setattr(cli_demo, "check_seed", lambda *a, **k: steps.append("check"))
    monkeypatch.setattr(cli_demo, "old_workflow_ids", lambda *a, **k: ["case-deraah-k-1"])
    monkeypatch.setattr(cli_demo, "stop_case_workflows",
                        lambda ids: steps.append(f"stop {ids}") or stopped)
    monkeypatch.setattr(cli_demo, "demo_seed",
                        lambda *a, **k: steps.append("seed") or called.append(1) or {})
    return CliRunner().invoke(cli.cli, ["demo-seed", *args]), called


def test_the_cli_stops_the_old_workflows_after_the_checks_and_before_the_wipe(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    order: list[str] = []
    result, _ = _cli(monkeypatch, "sqlite://", "--yes", stopped=1, order=order)
    assert result.exit_code == 0, result.output
    assert order == ["check", "stop ['case-deraah-k-1']", "seed"]
    assert "أُوقف 1" in result.output


def test_the_cli_seeds_with_a_warning_when_temporal_is_down(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    result, called = _cli(monkeypatch, "sqlite://", "--yes", stopped=None)
    assert result.exit_code == 0 and called == [1]
    assert "تعذّر الاتصال بـ Temporal" in result.output


def test_the_cli_stops_nothing_when_the_checks_refuse(monkeypatch: pytest.MonkeyPatch) -> None:
    import cli
    import cli_demo
    monkeypatch.delenv("APP_ENV", raising=False)
    order: list[str] = []
    _cli(monkeypatch, "sqlite://", order=order)              # stubs in place, no run

    def refuse(*_: object, **__: object) -> None:
        raise DemoError("مرفوض")
    monkeypatch.setattr(cli_demo, "check_seed", refuse)
    result = CliRunner().invoke(cli.cli, ["demo-seed", "--yes"])
    assert result.exit_code == 1 and "مرفوض" in result.output
    assert order == []                                       # no workflow stopped, no seed


def test_the_cli_shows_the_target_and_needs_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    url = "postgresql+psycopg://balady:local-pw@127.0.0.1:5432/balady"
    result, called = _cli(monkeypatch, url)
    assert result.exit_code == 1 and not called
    assert "127.0.0.1:5432/balady" in result.output and "--yes" in result.output
    assert "local-pw" not in result.output
    result, called = _cli(monkeypatch, url, "--yes")
    assert result.exit_code == 0 and called == [1]
    assert "local-pw" not in result.output


def test_the_cli_refuses_a_remote_database_even_with_yes(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    result, called = _cli(monkeypatch, REMOTE, "--yes")
    assert result.exit_code == 1 and not called
    assert "db.example.com" in result.output and "s3cret-pw" not in result.output


def test_the_cli_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    result, called = _cli(monkeypatch, "sqlite://", "--yes")
    assert result.exit_code == 1 and not called
    assert "الإنتاج" in result.output


def test_missing_storage_refuses_before_the_wipe(session: Session,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """The people upload files: incomplete S3 settings refuse the seed before it drops
    anything, not halfway through."""
    from app.services.storage import StorageConfigError
    for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_ALLOW_AWS"):
        monkeypatch.delenv(name, raising=False)
    set_storage(None)
    session.add(Company(tenant_id="deraah", name=demo.DEMO_COMPANY))
    session.commit()
    with pytest.raises(StorageConfigError):
        demo_seed(session)
    assert session.scalars(select(Company.name)).all() == [demo.DEMO_COMPANY]
