"""The step helpers of tests/steps.py find steps and tasks by key, whatever the order."""
import pytest
from sqlalchemy.orm import Session

from app.models import Branch, Case
from app.services.cases import open_due_cases

from .conftest import TODAY
from .steps import advance_to, open_task, step_keys, step_of, task_at, task_keys
from .test_cases import NOW, _asset


@pytest.fixture
def case(session: Session, branch: Branch) -> Case:
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    [c] = open_due_cases(session, today=TODAY)
    return c


def test_steps_and_tasks_are_found_by_key(session: Session, case: Case) -> None:
    keys = step_keys(case)
    assert keys[0] == task_keys(case)[0] and len(keys) == len(set(keys))
    assert step_of(case, "pay_sadad").key == "pay_sadad"
    task = advance_to(session, case, "pay_sadad", "assigned", now=NOW)
    assert task_at(case, "pay_sadad") is task is open_task(case) and task.state == "assigned"
    assert task_keys(case) == [keys[0], "pay_sadad"]
    assert task_at(case, keys[0]).state == "done"           # advance_to finished it


def test_a_missing_step_or_task_fails_loudly(session: Session, case: Case) -> None:
    with pytest.raises(AssertionError):
        step_of(case, "no_such_step")
    with pytest.raises(AssertionError):
        task_at(case, "close_case")                          # a step with no task yet
