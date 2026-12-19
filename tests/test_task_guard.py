"""At most one open task per step of a case (uq_tasks_open_step, migration 0012): the DB
refuses a duplicate, step_case recovers when an overlapping attempt started the step first,
and the migration resolves duplicates that already exist."""
import importlib.util
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import fix_sqlite_transactions
from app.migrations import alembic_config
from app.models import OPEN_TASK_STATES, Case, Task
from app.services import engine
from app.services.cases import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY
from .test_cases import _asset

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

NOW = datetime(2026, 1, 1, 9, 0)


@pytest.fixture
def case(session: Session, branch) -> Case:
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    [c] = open_due_cases(session, today=TODAY)
    return c


def _open(session: Session, case: Case) -> list[Task]:
    return [t for t in session.query(Task).filter_by(case_id=case.id)
            if t.state not in ("done", "cancelled", "skipped")]


def test_the_db_refuses_a_second_open_task_for_a_step(session: Session, case: Case) -> None:
    [first] = _open(session, case)
    session.add(Task(tenant_id=T, case_id=case.id, step_id=first.step_id, state="assigned"))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


@pytest.mark.parametrize("closed", ["done", "cancelled", "skipped"])
def test_a_closed_task_does_not_block_a_new_one(session: Session, case: Case,
                                                closed: str) -> None:
    [first] = _open(session, case)
    first.state = closed
    session.add(Task(tenant_id=T, case_id=case.id, step_id=first.step_id, state="pending"))
    session.flush()                                  # no error: only open tasks are unique


def test_step_case_goes_on_from_the_task_another_attempt_started(
        session: Session, case: Case, monkeypatch) -> None:
    [first] = _open(session, case)
    stale = {"current": True, "next": True}
    real_current, real_next = engine.current_task, engine.next_step

    def current(s: Session, c: Case) -> Task | None:   # this attempt read before the other
        if stale["current"]:
            stale["current"] = False
            return None
        return real_current(s, c)

    def next_(c: Case):                               # ...so it sees the step as not started
        if stale["next"]:
            stale["next"] = False
            return first.step
        return real_next(c)

    monkeypatch.setattr(engine, "current_task", current)
    monkeypatch.setattr(engine, "next_step", next_)
    result = engine.step_case(session, T, case.id, now=NOW)
    session.expire_all()
    assert [t.id for t in _open(session, case)] == [first.id]
    assert result.task_id == first.id


def test_migration_0012_cancels_duplicates_and_downgrades(tmp_path) -> None:
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'mig.db'}"))
    insert = text("INSERT INTO tasks (id, tenant_id, case_id, step_id, state, attempts, "
                  "created_at) VALUES (:id, 'deraah', 1, 1, :state, 0, CURRENT_TIMESTAMP)")
    try:
        with eng.begin() as c:
            command.upgrade(alembic_config(c), "0011_robot_registry")
            for id_, state in [(1, "done"), (2, "assigned"), (3, "rejected"), (4, "pending")]:
                c.execute(insert, {"id": id_, "state": state})
            c.execute(text("UPDATE tasks SET note = 'old', check_claimed_at = CURRENT_TIMESTAMP "
                           "WHERE id = 3"))
            command.upgrade(alembic_config(c), "0012_task_open_step_guard")
            states = dict(c.execute(text("SELECT id, state FROM tasks")).all())
            assert states == {1: "done", 2: "assigned", 3: "cancelled", 4: "cancelled"}
            note, claim = c.execute(text("SELECT note, check_claimed_at FROM tasks "
                                         "WHERE id = 3")).one()
            assert note.startswith("old | duplicate") and claim is None
            command.downgrade(alembic_config(c), "0011_robot_registry")
            c.execute(insert, {"id": 5, "state": "assigned"})    # no guard after downgrade
    finally:
        eng.dispose()


def test_the_migration_predicate_matches_the_model() -> None:
    """0012 keeps a frozen copy of the open states; a change to the model needs a migration."""
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0012_task_open_step_guard.py"
    spec = importlib.util.spec_from_file_location("m0012", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.OPEN_TASK_STATES == OPEN_TASK_STATES


def test_another_integrity_error_is_not_retried(session: Session, case: Case,
                                                monkeypatch) -> None:
    calls = []

    def broken(*args) -> None:
        calls.append(1)
        raise IntegrityError("INSERT", {}, Exception("FOREIGN KEY constraint failed"))

    monkeypatch.setattr(engine, "_step", broken)
    with pytest.raises(IntegrityError):
        engine.step_case(session, T, case.id, now=NOW)
    assert calls == [1]


class _Diag:
    def __init__(self, name: str) -> None:
        self.constraint_name = name


class _PgError(Exception):
    def __init__(self, name: str) -> None:
        super().__init__("duplicate key value violates unique constraint")
        self.diag = _Diag(name)


@pytest.mark.parametrize(("name", "expected"), [("uq_tasks_open_step", True),
                                                ("fk_tasks_case_id_cases", False)])
def test_postgres_conflicts_are_told_apart_by_constraint_name(name: str,
                                                              expected: bool) -> None:
    error = IntegrityError("INSERT", {}, _PgError(name))
    assert engine._is_open_step_conflict(error) is expected
