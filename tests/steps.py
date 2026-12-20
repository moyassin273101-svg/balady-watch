"""Test helpers that find a case's steps and tasks by step key, never by position.

A test that means "the task on submit_renewal" says so with `task_at(case, "submit_renewal")`;
`case.tasks[0]` or `template.steps[1]` would silently pick another step when a template's
order changes. Only a test about the order itself reads `step_keys()` / `task_keys()`.
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import Case, Task, TemplateStep

FINISHED = ("done", "skipped", "cancelled")


def step_keys(case: Case) -> list[str]:
    """The keys of the case's template steps, in their order (seq)."""
    return [s.key for s in sorted(case.template.steps, key=lambda s: s.seq)]


def task_keys(case: Case) -> list[str]:
    """The step keys of the case's tasks, in the order they were created."""
    return [t.step.key for t in sorted(case.tasks, key=lambda t: t.id)]


def step_of(case: Case, key: str) -> TemplateStep:
    """The case template's step `key`; fails when the template has no such step."""
    found = [s for s in case.template.steps if s.key == key]
    assert len(found) == 1, (key, step_keys(case))
    return found[0]


def task_at(case: Case, key: str) -> Task:
    """The latest task of the case on step `key`; fails when there is none."""
    tasks = sorted((t for t in case.tasks if t.step.key == key), key=lambda t: t.id)
    assert tasks, (key, task_keys(case))
    return tasks[-1]


def open_task(case: Case) -> Task:
    """The case's one open task, whatever its step; fails when there is none or more."""
    tasks = [t for t in case.tasks if t.state not in FINISHED]
    assert len(tasks) == 1, task_keys(case)
    return tasks[0]


def advance_to(session: Session, case: Case, key: str, state: str, *, now: datetime,
               assignee_id: int | None = None, assigned_hours_ago: float = 2,
               due_in_hours: float = 2, check_result: dict | None = None) -> Task:
    """Finish the case's open tasks and put a task on step `key` in `state`. Commits."""
    for t in case.tasks:
        if t.state not in FINISHED:
            t.state, t.completed_at = "done", now
    task = Task(tenant_id=case.tenant_id, case_id=case.id, step_id=step_of(case, key).id,
                state=state, assignee_id=assignee_id,
                assigned_at=now - timedelta(hours=assigned_hours_ago),
                due_at=now + timedelta(hours=due_in_hours), check_result=check_result,
                attempts=1 if check_result else 0)
    session.add(task)
    case.state = "waiting_human"
    session.commit()
    session.refresh(case)
    return task
