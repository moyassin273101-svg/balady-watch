"""Who gets a task email, queued in the transaction of the change (DESIGN §5). The worker's
mailer (app/services/mailer.py) sends them; nothing here talks to SMTP.

- assigned / returned / reminder: the task's assignee;
- overdue (100% of the SLA): the assignee and their direct manager (the branch's regional
  manager, else the licensing manager);
- escalated (150% of the SLA, or returned twice): the licensing manager;
- nafath: the portal account's Nafath owner (app/services/nafath.py).
"""
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Notification, Task, User
from app.services.assignment import default_assignee

MANAGER_ROLES: tuple[str, ...] = ("regional_manager", "licensing_manager")
ESCALATION_ROLES: tuple[str, ...] = ("licensing_manager",)


def queue(session: Session, task: Task, kind: str, users: Iterable[User | None],
          now: datetime | None = None) -> list[Notification]:
    """One email per distinct active recipient with an address. Flushes."""
    at = now or datetime.utcnow()
    rows: list[Notification] = []
    seen: set[int] = set()
    for user in users:
        if user is None or not user.is_active or not user.email or user.id in seen:
            continue
        seen.add(user.id)
        row = Notification(tenant_id=task.tenant_id, task_id=task.id, user_id=user.id,
                           kind=kind, status="queued", attempts=0, created_at=at)
        session.add(row)
        rows.append(row)
    session.flush()
    return rows


def manager_of(session: Session, task: Task) -> User | None:
    """The assignee's direct manager on the task's branch (never the assignee)."""
    branch = task.case.asset.branch
    for role in MANAGER_ROLES:
        person = default_assignee(session, task.tenant_id, [role], branch)
        if person is not None and person.id != task.assignee_id:
            return person
    return None


def escalation_target(session: Session, task: Task) -> User | None:
    return default_assignee(session, task.tenant_id, ESCALATION_ROLES, task.case.asset.branch)


def assigned(session: Session, task: Task, now: datetime | None = None) -> None:
    """A task was given to a person: tell them (`escalated` when it was escalated to them;
    an unassigned escalated task goes to the licensing manager instead)."""
    if task.assignee is not None:
        kind = "escalated" if task.state == "escalated" else "assigned"
        queue(session, task, kind, [task.assignee], now)
    elif task.state == "escalated":
        queue(session, task, "escalated", [escalation_target(session, task)], now)


def returned(session: Session, task: Task, now: datetime | None = None) -> None:
    """The agent sent a person's work back; on the second time it is escalated."""
    if task.state == "escalated":
        queue(session, task, "escalated", [escalation_target(session, task), task.assignee],
              now)
    else:
        queue(session, task, "returned", [task.assignee], now)
