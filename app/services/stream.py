"""Reading the case event outbox for the live stream (GET /cases/{id}/events/stream).

An event row only names what changed. It is rendered here, when it is sent, with the same
view functions the REST endpoints use: the reader always gets the row's current state in the
REST shape, limited to what this reader may see (branch scope, `can_run_robot`).
"""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import AgentStep, Case, CaseEvent, RobotRun, RobotRunStep, Task
from app.services import robot_views as robots
from app.services.access import Principal
from app.services.agent_steps import step_item
from app.services.cases import case_brief, scoped_case, task_view

FINAL_CASE_STATES = ("closed", "cancelled")
# Ids are given at INSERT but rows appear at COMMIT, so two writers on one case can commit
# out of id order: an event with a lower id may show up after the reader passed it. A read
# therefore looks back over the newest ids for rows written in the last seconds, and the
# caller says which ones it already sent.
LOOK_BACK_IDS = 200
LOOK_BACK = timedelta(seconds=10)


@dataclass(frozen=True)
class StreamEvent:
    id: int
    type: str
    data: dict[str, Any]


@dataclass(frozen=True)
class Batch:
    events: list[StreamEvent]
    last_id: int          # resume after this id (also covers events that had nothing to send)
    finished: bool        # the case is closed or cancelled and everything was sent


def _render(session: Session, principal: Principal, case: Case, event: CaseEvent,
            now: datetime | None) -> dict[str, Any] | None:
    """The event's data, or None when what it points at is gone. Every lookup is tied to the
    tenant and to this case, whatever the payload says."""
    tid, ref = case.tenant_id, event.payload_json or {}
    if event.type == "case":
        return case_brief(session, case, now)
    if event.type == "agent_step":
        step = session.scalars(select(AgentStep).where(
            AgentStep.tenant_id == tid, AgentStep.case_id == case.id,
            AgentStep.id == ref.get("agent_step_id"))).first()
        return None if step is None else step_item(step)
    if event.type == "task":
        task = session.scalars(select(Task).options(
            joinedload(Task.step), joinedload(Task.assignee), joinedload(Task.completer))
            .where(Task.tenant_id == tid, Task.case_id == case.id,
                   Task.id == ref.get("task_id"))).first()
        return None if task is None else robots.annotate_task(session, principal, case,
                                                              task_view(task))
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.case_id == case.id,
        RobotRun.id == ref.get("run_id"))).first()
    if run is None:
        return None
    if event.type == "robot_run":
        return robots.run_item(session, run, in_scope=principal.can(
            "robots", "read", case.asset.branch_id))
    step = session.scalars(select(RobotRunStep).where(
        RobotRunStep.tenant_id == tid, RobotRunStep.run_id == run.id,
        RobotRunStep.seq == ref.get("seq"))).first()
    return None if step is None else {"run_id": run.id, "step": robots.step_item(step)}


def read_events(session: Session, principal: Principal, case_id: int, after_id: int = 0,
                limit: int = 100, now: datetime | None = None,
                sent: Collection[int] = (), look_back: timedelta = LOOK_BACK) -> Batch | None:
    """The case's events after `after_id`, oldest first, plus the ones at or before it that
    were written within `look_back` and are not in `sent` (late commits; a reconnecting
    client may get such an event twice, which is harmless: events are upserts). None when
    the case is not in the caller's tenant or branch scope (cases:read)."""
    tid = principal.tenant_id
    case = scoped_case(session, tid, principal.branch_scope("cases", "read"), case_id)
    if case is None:
        return None
    late = and_(CaseEvent.id > after_id - LOOK_BACK_IDS, CaseEvent.id.not_in(sent),
                CaseEvent.at >= (now or datetime.utcnow()) - look_back)
    rows = session.scalars(select(CaseEvent).where(
        CaseEvent.tenant_id == tid, CaseEvent.case_id == case.id,
        or_(CaseEvent.id > after_id, late)).order_by(CaseEvent.id).limit(limit)).all()
    events = []
    for row in rows:
        data = _render(session, principal, case, row, now)
        if data is not None:
            events.append(StreamEvent(row.id, row.type, data))
    return Batch(events, max(after_id, rows[-1].id) if rows else after_id,
                 finished=case.state in FINAL_CASE_STATES and len(rows) < limit)
