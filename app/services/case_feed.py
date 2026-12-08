"""What the engine's relay reads (workflows/relay.py): the case_events outbox as a feed of
cases that changed, the running cases to (re)start after a worker restart, and the
workflow id stored on a case.

These are system reads for the worker, which serves every tenant: each row carries its
tenant_id, and the workflow of a case always works inside that tenant.
"""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Case, CaseEvent


@dataclass(frozen=True)
class ChangedCase:
    tenant_id: str
    case_id: int
    active: bool                     # still running (start the workflow if it is missing)


def last_event_id(session: Session) -> int:
    return session.scalar(select(func.max(CaseEvent.id))) or 0


@dataclass(frozen=True)
class Batch:
    cursor: int                      # the highest event id read
    events: dict[int, datetime]      # the event ids read (and when they were written)
    cases: list[ChangedCase]


def changed_since(session: Session, after: int, since: datetime | None = None,
                  skip: Collection[int] = (), limit: int = 500) -> Batch:
    """Cases with events after the cursor `after` (at most `limit` read), plus events at
    or below it written since `since` and not in `skip`: two writers may commit out of id
    order, so such an event can appear after the cursor passed it."""
    rows = list(session.execute(select(CaseEvent.id, CaseEvent.tenant_id, CaseEvent.case_id,
                                       CaseEvent.at).where(CaseEvent.id > after)
                                .order_by(CaseEvent.id).limit(limit)).all())
    if since is not None:
        rows += [r for r in session.execute(
            select(CaseEvent.id, CaseEvent.tenant_id, CaseEvent.case_id, CaseEvent.at)
            .where(CaseEvent.id <= after, CaseEvent.at >= since)).all() if r.id not in skip]
    cursor = max([after, *(r.id for r in rows)])
    keys = list(dict.fromkeys((r.tenant_id, r.case_id) for r in rows))
    if not keys:
        return Batch(cursor, {}, [])
    states = {(c.tenant_id, c.id): c.state for c in session.scalars(
        select(Case).where(tuple_(Case.tenant_id, Case.id).in_(keys)))}
    return Batch(cursor, {r.id: r.at for r in rows},
                 [ChangedCase(t, c, states.get((t, c)) in ACTIVE_CASE_STATES)
                  for t, c in keys if (t, c) in states])


def running_cases(session: Session) -> list[ChangedCase]:
    """Every case that still runs, every tenant (the worker's start-up reconcile)."""
    return [ChangedCase(c.tenant_id, c.id, True) for c in session.scalars(
        select(Case).where(Case.state.in_(ACTIVE_CASE_STATES)).order_by(Case.id))]


def set_workflow_id(session: Session, tenant_id: str, case_id: int, workflow_id: str) -> None:
    """Record the case's workflow id once. Commits."""
    session.execute(update(Case).where(Case.tenant_id == tenant_id, Case.id == case_id,
                                       Case.temporal_workflow_id.is_(None))
                    .values(temporal_workflow_id=workflow_id))
    session.commit()
