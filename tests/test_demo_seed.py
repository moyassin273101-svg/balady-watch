"""`python cli.py demo-seed` (app/services/demo.py): staged cases, idempotent, refused in
production and over real data."""
from collections.abc import Iterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from app.models import (
    AgentStep,
    Asset,
    Branch,
    Case,
    Company,
    Notification,
    RobotRun,
    Task,
    User,
    UserRole,
)
from app.services import demo
from app.services.demo import DemoError, demo_seed
from app.services.storage import MemoryStorage, set_storage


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


def test_the_demo_cases_are_at_their_stages(session: Session) -> None:
    staged = demo_seed(session)
    assert set(staged) == set(demo.STAGES)
    new = session.get(Case, staged["RYD-003"])
    assert [(t.step.key, t.state) for t in new.tasks] == [("check_requirements", "pending")]
    assert new.asset.days_left(new.opened_at.date()) == 90
    paying = _open_task(session, staged["BRD-006"])
    assert (paying.step.key, paying.state, paying.assignee.email) == (
        "pay_sadad", "assigned", "accountant@deraah.test")
    late = _open_task(session, staged["RYD-001"])
    assert (late.step.key, late.state, late.assignee.email) == (
        "complete_documents", "escalated", "licensing.manager@deraah.test")
    closed = session.get(Case, staged["JBL-003"])
    assert closed.state == "closed" and closed.asset.days_left(closed.closed_at.date()) == 365
    handed = session.scalars(select(Task).where(Task.case_id == staged["JED-014"])).one()
    assert handed.check_result["handoff"] and "الدفاع المدني" in handed.check_result["reason"]
    officer = session.scalars(select(User).where(User.email == demo.OFFICER)).one()
    assert officer.display_name == demo.NAMES[demo.OFFICER]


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
    with pytest.raises(DemoError, match="الإنتاج"):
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


def test_the_cli_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    import cli
    import cli_demo
    monkeypatch.setenv("APP_ENV", "production")
    called: list[int] = []
    monkeypatch.setattr(cli_demo, "demo_seed", lambda *a, **k: called.append(1))
    result = CliRunner().invoke(cli.cli, ["demo-seed"])
    assert result.exit_code == 1 and not called
    assert "الإنتاج" in result.output
