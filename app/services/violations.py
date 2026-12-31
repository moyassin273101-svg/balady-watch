"""Reading violations: the list (filters, paging) and its summary, in the caller's scope.

Scope: a violation linked to a license follows the license's branch (assets:read branch
scope); an unlinked one is visible to global scope only.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models import Violation
from app.services.violation_alerts import DEADLINE_DAYS
from app.timeutil import riyadh_today
from app.violation_rules import REPEAT_FROM


@dataclass(frozen=True)
class ViolationFilters:
    status: str | None = None
    branch_id: int | None = None
    needs_review: bool | None = None
    linked: bool | None = None
    invoice_status: str | None = None
    deadline_within: int | None = None
    q: str | None = None


def _scoped(tid: str, scope: frozenset[int] | None) -> Select:
    q = select(Violation).where(Violation.tenant_id == tid)
    if scope is not None:           # not global: linked rows of the caller's branches only
        q = q.where(Violation.branch_id.in_(scope))
    return q


def list_violations(session: Session, tid: str, scope: frozenset[int] | None,
                    f: ViolationFilters, limit: int, offset: int,
                    today: date | None = None) -> tuple[list[Violation], int]:
    q = _scoped(tid, scope)
    if f.status:
        q = q.where(Violation.status == f.status)
    if f.branch_id is not None:
        q = q.where(Violation.branch_id == f.branch_id)
    if f.needs_review is not None:
        q = q.where(Violation.needs_review.is_(f.needs_review))
    if f.invoice_status:
        q = q.where(Violation.invoice_status == f.invoice_status)
    if f.linked is not None:
        q = q.where(Violation.asset_id.is_not(None) if f.linked else Violation.asset_id.is_(None))
    if f.deadline_within is not None:
        day = today or riyadh_today()
        q = q.where(Violation.objection_deadline.between(
            day, day + timedelta(days=f.deadline_within)))
    if f.q:
        like = f"%{f.q}%"
        q = q.where(or_(Violation.violation_no.ilike(like), Violation.license_no.ilike(like)))
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = session.scalars(q.order_by(Violation.objection_deadline.is_(None),
                                      Violation.objection_deadline, Violation.id)
                           .limit(limit).offset(offset)).all()
    return list(rows), total


def summary(session: Session, tid: str, scope: frozenset[int] | None,
            today: date | None = None) -> dict[str, object]:
    day = today or riyadh_today()
    base = _scoped(tid, scope).subquery()
    v = base.c

    def count(*where: Any) -> int:
        return session.scalar(select(func.count()).select_from(base).where(*where)) or 0
    fines = session.scalar(select(func.coalesce(func.sum(v.fine_amount), 0))
                           .select_from(base).where(v.status == "open"))
    return {
        "open": count(v.status == "open"),
        "deadline_within_7_days": count(
            v.status == "open", v.needs_review.is_(False),
            v.objection_deadline.between(day, day + timedelta(days=DEADLINE_DAYS))),
        "open_fines_total": Decimal(str(fines or 0)).quantize(Decimal("0.01")),
        "needs_review": count(v.needs_review.is_(True)),
        "unpaid_fines": count(v.invoice_status == "unpaid", v.fine_amount > 0),
        "unpaid_fines_total": Decimal(str(session.scalar(
            select(func.coalesce(func.sum(v.fine_amount), 0)).select_from(base).where(
                v.invoice_status == "unpaid", v.fine_amount > 0)) or 0)).quantize(Decimal("0.01")),
        "repeated": count(v.repeat_count >= REPEAT_FROM),
        "unlinked": count(v.asset_id.is_(None)),
    }
