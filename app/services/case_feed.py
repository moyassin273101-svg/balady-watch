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

from app.models import ACTIVE_CASE_STATES, Case, CaseEvent, Task, Tenant


@dataclass(frozen=True)
class ChangedCase:
    tenant_id: str
    case_id: int
    active: bool                     # still running (start the workflow if it is missing)
    workflow_id: str = ""            # the stored one, else the new one (workflow_id_of)
    request_id: str = ""             # the newest event's API request id (Temporal header)


def new_workflow_id(tenant_id: str, workflow_key: str, case_id: int) -> str:
    """case-<tenant>-<key>-<case>: the key is new with each database (tenants.workflow_key),
    so a workflow left by a wiped database never has the id of a new case."""
    return f"case-{tenant_id}-{workflow_key}-{case_id}"


def _ids(session: Session, cases: list[Case]) -> dict[tuple[str, int], str]:
    keys = dict(session.execute(select(Tenant.id, Tenant.workflow_key).where(
        Tenant.id.in_({c.tenant_id for c in cases}))).all()) if cases else {}
    return {(c.tenant_id, c.id): c.temporal_workflow_id
            or new_workflow_id(c.tenant_id, keys[c.tenant_id], c.id) for c in cases}


def workflow_id_of(session: Session, tenant_id: str, case_id: int) -> str | None:
    """The case's workflow id: the stored one, else the one the relay will start."""
    case = session.scalars(select(Case).where(Case.tenant_id == tenant_id,
                                              Case.id == case_id)).one_or_none()
    return _ids(session, [case])[(tenant_id, case_id)] if case is not None else None


def owns(session: Session, tenant_id: str, case_id: int, workflow_id: str) -> bool:
    """The workflow runs this case of this database. False for a workflow left on Temporal
    by a wiped database (demo-seed): it must not move the new case that reuses the id."""
    return workflow_id_of(session, tenant_id, case_id) == workflow_id


def owns_task(session: Session, tenant_id: str, task_id: int, workflow_id: str) -> bool:
    case_id = session.scalar(select(Task.case_id).where(Task.tenant_id == tenant_id,
                                                        Task.id == task_id))
    return case_id is not None and owns(session, tenant_id, case_id, workflow_id)


def stored_workflow_ids(session: Session, tenant_id: str) -> list[str]:
    """Every workflow id stored on the tenant's cases (demo-seed stops them before a wipe)."""
    return list(session.scalars(select(Case.temporal_workflow_id).where(
        Case.tenant_id == tenant_id, Case.temporal_workflow_id.is_not(None))))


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
    columns = (CaseEvent.id, CaseEvent.tenant_id, CaseEvent.case_id, CaseEvent.at,
               CaseEvent.request_id)
    rows = list(session.execute(select(*columns).where(CaseEvent.id > after)
                                .order_by(CaseEvent.id).limit(limit)).all())
    if since is not None:
        rows += [r for r in session.execute(
            select(*columns).where(CaseEvent.id <= after, CaseEvent.at >= since)).all()
            if r.id not in skip]
    cursor = max([after, *(r.id for r in rows)])
    keys = list(dict.fromkeys((r.tenant_id, r.case_id) for r in rows))
    if not keys:
        return Batch(cursor, {}, [])
    cases = list(session.scalars(select(Case).where(tuple_(Case.tenant_id, Case.id).in_(keys))))
    states, ids = {(c.tenant_id, c.id): c.state for c in cases}, _ids(session, cases)
    newest = {(r.tenant_id, r.case_id): r.request_id or ""
              for r in sorted(rows, key=lambda r: r.id)}
    return Batch(cursor, {r.id: r.at for r in rows},
                 [ChangedCase(t, c, states[(t, c)] in ACTIVE_CASE_STATES, ids[(t, c)],
                              newest[(t, c)])
                  for t, c in keys if (t, c) in states])


def running_cases(session: Session) -> list[ChangedCase]:
    """Every case that still runs, every tenant (the worker's start-up reconcile)."""
    cases = list(session.scalars(select(Case).where(Case.state.in_(ACTIVE_CASE_STATES))
                                 .order_by(Case.id)))
    ids = _ids(session, cases)
    return [ChangedCase(c.tenant_id, c.id, True, ids[(c.tenant_id, c.id)]) for c in cases]


def set_workflow_id(session: Session, tenant_id: str, case_id: int, workflow_id: str) -> None:
    """Record the case's workflow id once. Commits."""
    session.execute(update(Case).where(Case.tenant_id == tenant_id, Case.id == case_id,
                                       Case.temporal_workflow_id.is_(None))
                    .values(temporal_workflow_id=workflow_id))
    session.commit()
