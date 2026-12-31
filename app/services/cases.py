"""Renewal cases: the read models the API serves (docs/API_CONTRACT_P2.md: CaseItem,
CaseDetail, Task). Opening them is in case_opening.py (re-exported here)."""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    ACTIONABLE_TASK_STATES,
    ACTIVE_CASE_STATES,
    OPEN_TASK_STATES,
    Asset,
    Branch,
    Case,
    Region,
    Task,
    TemplateStep,
    User,
    case_ref,
)
from app.services.case_opening import (  # noqa: F401  (re-exported)
    has_running_case,
    open_case,
    open_due_cases,
)
from app.tenancy import current_tenant
from app.timeutil import riyadh_date, riyadh_today, utc_now

# --- Read models ---------------------------------------------------------------------


@dataclass(frozen=True)
class CaseFilters:
    states: Collection[str] = ()
    branch_code: str | None = None
    region: str | None = None
    asset_kind: str | None = None
    assignee_id: int | None = None
    overdue: bool | None = None


def person(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {"id": user.id, "name": user.display_name or user.email, "email": user.email}


def is_overdue(task: Task, now: datetime) -> bool:
    return (task.state in ACTIONABLE_TASK_STATES and task.due_at is not None
            and now >= task.due_at)


def task_view(task: Task) -> dict[str, Any]:
    """The contract's Task shape."""
    result = task.check_result or None
    return {
        "id": task.id, "step_id": task.step_id, "seq": task.step.seq,
        "step_name": task.step.name, "step_type": task.step.type,
        "requires_evidence": bool(task.step.requires_evidence),
        "assignee": person(task.assignee), "state": task.state,
        "assigned_at": task.assigned_at, "due_at": task.due_at,
        "completed_by": person(task.completer), "completed_at": task.completed_at,
        "note": task.note, "evidence_file_id": task.evidence_file_id,
        "check_result": result,
        "return_reason": (result or {}).get("reason") if task.state == "rejected" else None,
        "attempts": task.attempts,
        "robot": None, "can_run_robot": False,     # P2.2 (robot definitions)
        "outcomes": task.step.outcomes, "outcome": task.outcome,
        "stage_no": task.step.stage, **_masar_fields(task),
    }


def _masar_fields(task: Task) -> dict[str, Any]:
    from app.services.masar_view import fields  # masar_view imports this module's users
    return fields(task)


def _upcoming_view(step: TemplateStep) -> dict[str, Any]:
    return {
        "id": None, "step_id": step.id, "seq": step.seq, "step_name": step.name,
        "step_type": step.type, "requires_evidence": bool(step.requires_evidence),
        "assignee": None, "state": "upcoming", "assigned_at": None, "due_at": None,
        "completed_by": None, "completed_at": None, "note": None, "evidence_file_id": None,
        "check_result": None, "return_reason": None, "attempts": 0,
        "robot": None, "can_run_robot": False, "outcomes": step.outcomes, "outcome": None,
        "waiting_ar": None, "waiting_for": None, "masar_branch_candidates": None,
        "masar_request_open": None, "stage_no": step.stage,
    }


def _current_task(tasks: list[Task]) -> Task | None:
    open_ = [t for t in tasks if t.state in OPEN_TASK_STATES]
    return min(open_, key=lambda t: (t.step.seq, t.id)) if open_ else None


def _case_item(c: Case, open_tasks: list[Task], today: date, now: datetime) -> dict[str, Any]:
    from app.services import stages  # stages -> handoff -> notify import this module
    asset, branch = c.asset, c.asset.branch
    current = None if c.state in ("closed", "cancelled") else _current_task(open_tasks)
    return {
        "id": c.id, "ref": case_ref(c.id), "asset_id": asset.id, "asset_kind": asset.kind,
        "asset_number": asset.number, "branch_id": branch.id, "branch_code": branch.code,
        "branch_name": branch.name, "region_code": branch.region.code if branch.region else None,
        "template_id": c.template_id, "template_kind": c.template.kind,
        "template_version": c.template.version, "stage": stages.current_stage(c, open_tasks),
        "trigger": c.trigger, "violation_id": c.violation_id,
        "violation_no": c.violation.violation_no if c.violation is not None else None, "state": c.state, "outcome": c.outcome,
        "opened_at": c.opened_at, "closed_at": c.closed_at, "expiry_date": asset.expiry_date,
        "days_left": asset.days_left(today),
        "current_step": None if current is None else {
            "name": current.step.name, "type": current.step.type,
            "assignee": person(current.assignee), "due_at": current.due_at,
            "overdue": is_overdue(current, now),
        },
    }


def _overdue_clause(tid: str, now: datetime) -> Any:
    return exists().where(Task.tenant_id == tid, Task.case_id == Case.id,
                          Task.state.in_(ACTIONABLE_TASK_STATES),
                          Task.due_at.is_not(None), Task.due_at <= now)


def _scoped_cases(session: Session, tid: str, branch_ids: Collection[int] | None) -> Any:
    q = (select(Case).join(Asset, Case.asset_id == Asset.id)
         .join(Branch, Asset.branch_id == Branch.id)
         .where(Case.tenant_id == tid, Asset.tenant_id == tid, Branch.tenant_id == tid))
    if branch_ids is not None:
        q = q.where(Branch.id.in_(branch_ids))
    return q


def scoped_case(session: Session, tid: str, branch_ids: Collection[int] | None,
                case_id: int) -> Case | None:
    """The case, or None when it is not in the tenant or outside branch_ids (None = every
    branch). Callers answer None with a 404, so ids of other branches are not revealed."""
    return session.scalars(_scoped_cases(session, tid, branch_ids)
                           .where(Case.id == case_id)).first()


def _open_tasks(session: Session, tid: str, case_ids: list[int]) -> dict[int, list[Task]]:
    by_case: dict[int, list[Task]] = {cid: [] for cid in case_ids}
    if not case_ids:
        return by_case
    rows = (session.query(Task)
            .options(joinedload(Task.step), joinedload(Task.assignee))
            .filter(Task.tenant_id == tid, Task.case_id.in_(case_ids),
                    Task.state.in_(OPEN_TASK_STATES)).all())
    for t in rows:
        by_case[t.case_id].append(t)
    return by_case


def list_cases(session: Session, branch_ids: Collection[int] | None,
               filters: CaseFilters | None = None, limit: int = 50, offset: int = 0,
               today: date | None = None, now: datetime | None = None,
               tenant_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
    """(page of CaseItems, total matching). branch_ids=None means every branch of the
    tenant. Order: overdue first, then fewest days left."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    at = now or utc_now()
    f = filters or CaseFilters()
    q = _scoped_cases(session, tid, branch_ids)
    if f.states:
        q = q.where(Case.state.in_(list(f.states)))
    if f.branch_code:
        q = q.where(Branch.code == f.branch_code)
    if f.region:
        q = q.where(Branch.region_id.in_(
            select(Region.id).where(Region.tenant_id == tid, Region.code == f.region)))
    if f.asset_kind:
        q = q.where(Asset.kind == f.asset_kind)
    if f.assignee_id is not None:
        q = q.where(exists().where(Task.tenant_id == tid, Task.case_id == Case.id,
                                   Task.state.in_(OPEN_TASK_STATES),
                                   Task.assignee_id == f.assignee_id))
    overdue = _overdue_clause(tid, at)
    if f.overdue is True:
        q = q.where(overdue)
    elif f.overdue is False:
        q = q.where(~overdue)
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    page = session.scalars(
        q.options(joinedload(Case.asset).joinedload(Asset.branch).joinedload(Branch.region),
                  joinedload(Case.template), joinedload(Case.violation))
        .order_by(case((overdue, 0), else_=1), Asset.expiry_date, Case.id)
        .limit(limit).offset(offset)).unique().all()
    tasks = _open_tasks(session, tid, [c.id for c in page])
    return [_case_item(c, tasks[c.id], day, at) for c in page], total


def get_case(session: Session, case_id: int, branch_ids: Collection[int] | None,
             today: date | None = None, now: datetime | None = None,
             tenant_id: str | None = None) -> dict[str, Any] | None:
    """CaseItem + timeline (every template step in seq order) + documents, or None when the
    case is not in the tenant or outside branch_ids."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    at = now or utc_now()
    c = scoped_case(session, tid, branch_ids, case_id)
    if c is None:
        return None
    tasks = (session.query(Task)
             .options(joinedload(Task.step), joinedload(Task.assignee),
                      joinedload(Task.completer))
             .filter(Task.tenant_id == tid, Task.case_id == c.id).order_by(Task.id).all())
    latest: dict[int, Task] = {}
    for t in tasks:
        latest[t.step_id] = t                      # a step's newest task wins
    # A skipped step has a task row in state `skipped` (written by the engine when its
    # skip_if holds); a step with no task row has not been reached.
    timeline = [task_view(latest[step.id]) if step.id in latest else _upcoming_view(step)
                for step in sorted(c.template.steps, key=lambda s: s.seq)]
    item = _case_item(c, [t for t in tasks if t.state in OPEN_TASK_STATES], day, at)
    from app.services import stages  # as robot_views below: they import this module
    from app.services.robot_views import case_documents
    views = stages.stage_views(session, c, tasks)
    brief = stages.detail_brief(item["stage"], views)
    return {**item, "timeline": timeline, "documents": case_documents(session, tid, c.id),
            "stages": views, "stage_total": stages.stage_total(c),
            "stage": brief, "current_stage": brief}


def case_brief(session: Session, c: Case, now: datetime | None = None,
               today: date | None = None) -> dict[str, Any]:
    """The `case` event of the live stream: { id, state, current_step }."""
    tasks = _open_tasks(session, c.tenant_id, [c.id])[c.id]
    at = now or utc_now()
    item = _case_item(c, tasks, today or riyadh_date(at), at)
    return {"id": c.id, "state": c.state, "current_step": item["current_step"]}


# --- Dashboard counts ----------------------------------------------------------------


def case_counts(session: Session, branch_ids: Collection[int] | None,
                now: datetime | None = None,
                tenant_id: str | None = None) -> dict[str, Any]:
    """Cases by state and open-task counts over the scope (for /dashboard/summary)."""
    tid = current_tenant(tenant_id)
    at = now or utc_now()
    scoped = _scoped_cases(session, tid, branch_ids).subquery()
    by_state = dict(session.execute(
        select(scoped.c.state, func.count()).group_by(scoped.c.state)).all())
    tasks = (select(func.count()).select_from(Task)
             .where(Task.tenant_id == tid, Task.case_id.in_(select(scoped.c.id)),
                    Task.state.in_(ACTIONABLE_TASK_STATES)))
    overdue = tasks.where(and_(Task.due_at.is_not(None), Task.due_at <= at))
    return {
        "cases_by_state": by_state,
        "cases_active": sum(n for s, n in by_state.items() if s in ACTIVE_CASE_STATES),
        "tasks_waiting_human": session.scalar(tasks) or 0,
        "tasks_overdue": session.scalar(overdue) or 0,
    }
