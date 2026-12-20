"""Tasks as people see them: GET /me/tasks (docs/API_CONTRACT_P2.md, "My Tasks")."""
from collections.abc import Collection
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import ACTIONABLE_TASK_STATES, Asset, Branch, Case, Task, case_ref
from app.services.cases import is_overdue, task_view
from app.services.sla import sla_ratio, sla_stage
from app.tenancy import current_tenant
from app.timeutil import riyadh_today, utc_now

# What "my tasks" shows: the ones waiting for me, and the ones I sent that the agent is
# still verifying (shown as waiting for verification).
MY_TASK_STATES: tuple[str, ...] = (*ACTIONABLE_TASK_STATES, "submitted", "checking")


def my_task_item(task: Task, today: date, now: datetime) -> dict[str, Any]:
    asset = task.case.asset
    ratio = sla_ratio(task, now)
    return {**task_view(task), "case_id": task.case_id, "case_ref": case_ref(task.case_id),
            "branch_code": asset.branch.code, "branch_name": asset.branch.name,
            "asset_kind": asset.kind, "expiry_date": asset.expiry_date,
            "days_left": asset.days_left(today), "sla_ratio": ratio,
            "sla_stage": sla_stage(ratio),
            "overdue": is_overdue(task, now)}


def my_tasks(session: Session, user_id: int, branch_ids: Collection[int] | None,
             limit: int = 50, offset: int = 0, today: date | None = None,
             now: datetime | None = None, tenant_id: str | None = None
             ) -> tuple[list[dict[str, Any]], int]:
    """(page, total) of the open tasks assigned to the user, inside branch_ids (None = every
    branch): a task on a branch the user no longer covers is not shown. Order: overdue
    first, then the nearest due date (tasks without one last)."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    at = now or utc_now()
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
