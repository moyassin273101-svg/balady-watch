"""The dashboard's action list «تحتاج تدخّل» (docs/features/license-dashboard-api.md): what
needs a person, ranked by urgency, paged on the server. One UNION query and one query for
the details of the page, whatever the number of branches.

Ranks (then soonest expiry or due time first):
  0 expiry_not_updated  renewed, but the new expiry could not be read (expiry_missing)
  1 expired_no_case     expired (band rule), no running case
  2 expiring_no_case    0 to 30 days left, no running case
  3 suspended           suspended by the authority
  4 cancelled           cancelled by the authority
  5 overdue_task        a person's task past its due time (cases:read)
  6 waiting_on_person   a person's task not yet due (cases:read)
  7 expired_in_case     expired, a renewal case is running
Only current licenses of active branches in the caller's scope.
"""
from collections.abc import Collection
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Date, DateTime, Integer, and_, exists, func, literal, null, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import ACTIONABLE_TASK_STATES, ACTIVE_CASE_STATES, Asset, Branch, Case, Task
from app.portals.registry import kind_labels
from app.services.license_dashboard import scoped_branches
from app.timeutil import riyadh_today, utc_now

REASONS: dict[str, str] = {
    "expiry_not_updated": "تم التجديد ولم يُحدَّث تاريخ الانتهاء",
    "expired_no_case": "منتهية ولا توجد حالة تجديد",
    "expiring_no_case": "تنتهي خلال 30 يومًا ولا توجد حالة تجديد",
    "suspended": "موقوفة من الجهة المُصدِرة",
    "cancelled": "ملغاة من الجهة المُصدِرة",
    "overdue_task": "مهمة متأخرة عن موعدها",
    "waiting_on_person": "حالة تنتظر إجراءً من شخص",
    "expired_in_case": "منتهية وحالة التجديد جارية",
}


def _running_case() -> Any:
    return (select(func.min(Case.id)).where(Case.asset_id == Asset.id,
                                            Case.tenant_id == Asset.tenant_id,
                                            Case.violation_id.is_(None),
                                            Case.state.in_(ACTIVE_CASE_STATES))
            .scalar_subquery())


def _assets(tid: str, branch_ids: Collection[int] | None) -> Any:
    q = (select(Asset.id).join(Branch, Asset.branch_id == Branch.id)
         .where(Asset.tenant_id == tid, Branch.tenant_id == tid, Branch.is_active.is_(True),
                Asset.superseded_at.is_(None)))
    return q.where(Branch.id.in_(branch_ids)) if branch_ids is not None else q


def _asset_items(tid: str, branch_ids: Collection[int] | None, day: date) -> list[Any]:
    case_id = _running_case()
    # a case about a violation does not renew the license: it never counts here
    has_case = exists().where(Case.asset_id == Asset.id, Case.tenant_id == tid,
                              Case.violation_id.is_(None),
                              Case.state.in_(ACTIVE_CASE_STATES))
    blocked = Asset.status.in_(("suspended", "cancelled"))
    marked = Asset.expiry_update_due_at.is_not(None)
    expired = and_(~blocked, or_(Asset.status == "expired", Asset.expiry_date < day))
    soon = and_(~blocked, ~expired, Asset.expiry_date <= day + timedelta(days=30))
    picks = ((0, "expiry_not_updated", and_(marked, ~blocked)),
             (1, "expired_no_case", and_(expired, ~has_case, ~marked)),
             (2, "expiring_no_case", and_(soon, ~has_case, ~marked)),
             (3, "suspended", Asset.status == "suspended"),
             (4, "cancelled", Asset.status == "cancelled"),
             (7, "expired_in_case", and_(expired, has_case, ~marked)))
    return [_assets(tid, branch_ids).with_only_columns(
                literal(rank, Integer).label("rank"), literal(reason).label("reason"),
                Asset.id.label("asset_id"), case_id.label("case_id"),
                null().cast(Integer).label("task_id"), Asset.expiry_date.label("sort_date"),
                null().cast(DateTime).label("sort_at")).where(cond)
            for rank, reason, cond in picks]


def _task_items(tid: str, branch_ids: Collection[int] | None, now: datetime) -> list[Any]:
    base = (_assets(tid, branch_ids).join(Case, Case.asset_id == Asset.id)
            .join(Task, Task.case_id == Case.id)
            .where(Case.tenant_id == tid, Task.tenant_id == tid,
                   Case.state.in_(ACTIVE_CASE_STATES),
                   Task.state.in_(ACTIONABLE_TASK_STATES)))
    late = and_(Task.due_at.is_not(None), Task.due_at <= now)
    return [base.with_only_columns(
                literal(rank, Integer).label("rank"), literal(reason).label("reason"),
                Asset.id.label("asset_id"), Case.id.label("case_id"),
                Task.id.label("task_id"), null().cast(Date).label("sort_date"),
                Task.due_at.label("sort_at")).where(cond)
            for rank, reason, cond in ((5, "overdue_task", late),
                                       (6, "waiting_on_person", ~late))]


def _item(row: Any, asset: Asset, labels: dict[str, str], day: date) -> dict[str, Any]:
    b = asset.branch
    target = ("case", row.case_id) if row.case_id else ("asset", asset.id)
    return {"rank": row.rank, "reason": row.reason, "reason_label": REASONS[row.reason],
            "asset_id": asset.id, "kind": asset.kind,
            "kind_label": labels.get(asset.kind, asset.kind), "number": asset.number,
            "branch_id": b.id, "branch_code": b.code, "branch_name": b.name,
            "region_code": b.region.code if b.region else None,
            "expiry_date": asset.expiry_date, "days_left": (asset.expiry_date - day).days,
            "case_id": row.case_id, "task_id": row.task_id, "due_at": row.sort_at,
            "target": {"type": target[0], "id": target[1]}}


def action_list(session: Session, tid: str, asset_branches: Collection[int] | None,
                case_branches: Collection[int] | None, limit: int = 20, offset: int = 0,
                region: str | None = None, day: date | None = None,
                now: datetime | None = None) -> tuple[list[dict[str, Any]], int]:
    """(page of items, total). case_branches=frozenset(): no task items (no cases:read).
    region: one region's branches (NO_REGION: branches without one)."""
    day, at = day or riyadh_today(), now or utc_now()
    if region is not None:
        asset_branches = set(session.scalars(scoped_branches(tid, asset_branches, region)
                                             .with_only_columns(Branch.id)))
    if asset_branches is not None:       # task items: within the assets scope too
        case_branches = (set(asset_branches) if case_branches is None
                         else set(asset_branches) & set(case_branches))
    parts = _asset_items(tid, asset_branches, day)
    if case_branches is None or case_branches:
        parts += _task_items(tid, case_branches, at)
    union = parts[0].union_all(*parts[1:]).subquery()
    total = session.scalar(select(func.count()).select_from(union)) or 0
    rows = session.execute(select(union).order_by(
        union.c.rank, union.c.sort_date, union.c.sort_at, union.c.asset_id, union.c.task_id)
        .limit(limit).offset(offset)).all()
    assets = {a.id: a for a in session.scalars(
        select(Asset).options(joinedload(Asset.branch).joinedload(Branch.region))
        .where(Asset.tenant_id == tid, Asset.id.in_({r.asset_id for r in rows})))}
    labels = kind_labels()
    return [_item(r, assets[r.asset_id], labels, day) for r in rows], total
