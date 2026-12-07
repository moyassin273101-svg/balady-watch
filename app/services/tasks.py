"""Tasks as people see them: GET /me/tasks (docs/API_CONTRACT_P2.md, "My Tasks")."""
from collections.abc import Collection
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import ACTIONABLE_TASK_STATES, Asset, Branch, Case, Task, case_ref
from app.services.cases import is_overdue, task_view
from app.tenancy import current_tenant

# What "my tasks" shows: the ones waiting for me, and the ones I sent that the agent is
# still verifying (shown as waiting for verification).
MY_TASK_STATES: tuple[str, ...] = (*ACTIONABLE_TASK_STATES, "submitted", "checking")


def sla_ratio(task: Task, now: datetime) -> float | None:
    """(now − assigned_at) / (due_at − assigned_at); None without both dates (DESIGN §5:
    ≥ 0.5 reminder, ≥ 1 overdue, ≥ 1.5 escalated)."""
    if task.assigned_at is None or task.due_at is None or task.due_at <= task.assigned_at:
        return None
    return round((now - task.assigned_at) / (task.due_at - task.assigned_at), 3)


def my_task_item(task: Task, today: date, now: datetime) -> dict[str, Any]:
    asset = task.case.asset
    return {**task_view(task), "case_id": task.case_id, "case_ref": case_ref(task.case_id),
            "branch_code": asset.branch.code, "branch_name": asset.branch.name,
            "asset_kind": asset.kind, "expiry_date": asset.expiry_date,
            "days_left": asset.days_left(today), "sla_ratio": sla_ratio(task, now),
            "overdue": is_overdue(task, now)}


def my_tasks(session: Session, user_id: int, branch_ids: Collection[int] | None,
             limit: int = 50, offset: int = 0, today: date | None = None,
             now: datetime | None = None, tenant_id: str | None = None
             ) -> tuple[list[dict[str, Any]], int]:
    """(page, total) of the open tasks assigned to the user, inside branch_ids (None = every
    branch): a task on a branch the user no longer covers is not shown. Order: overdue
    first, then the nearest due date (tasks without one last)."""
    tid = current_tenant(tenant_id)
    day = today or date.today()
    at = now or datetime.utcnow()
    q = (select(Task).join(Case, Task.case_id == Case.id)
         .join(Asset, Case.asset_id == Asset.id).join(Branch, Asset.branch_id == Branch.id)
         .where(Task.tenant_id == tid, Case.tenant_id == tid, Asset.tenant_id == tid,
                Branch.tenant_id == tid, Task.assignee_id == user_id,
                Task.state.in_(MY_TASK_STATES)))
    if branch_ids is not None:
        q = q.where(Branch.id.in_(branch_ids))
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    overdue = (Task.state.in_(ACTIONABLE_TASK_STATES) & Task.due_at.is_not(None)
               & (Task.due_at <= at))
    page = session.scalars(
        q.options(joinedload(Task.step), joinedload(Task.assignee), joinedload(Task.completer),
                  joinedload(Task.case).joinedload(Case.asset).joinedload(Asset.branch))
        .order_by(case((overdue, 0), else_=1), case((Task.due_at.is_(None), 1), else_=0),
                  Task.due_at, Task.id)
        .limit(limit).offset(offset)).unique().all()
    return [my_task_item(t, day, at) for t in page], total
