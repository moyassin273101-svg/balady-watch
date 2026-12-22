"""Waiting for the evictions officer's reply in Masar (renewal v4 design §e, owner's PR 4
brief): the reply step's task stays with the reply robot, and the platform counts the days
since the Masar request was opened.

| days since the request | stage | action                                                     |
| ≥ MASAR_REPLY_ALERT_DAYS (3)    | 1 | an alert and a reminder to the licensing manager   |
| ≥ MASAR_REPLY_ESCALATE_DAYS (7) | 2 | the case turns `escalated`; the licensing manager  |
|                                 |   | and their manager are notified                      |

Calendar days (the owner's brief; the design's business days are a follow-up). It runs in
the step engine beside the person SLA (`tasks.sla_stage` keeps the stage, so nothing is
sent twice) and returns the seconds to the next stage for the workflow's timer: no new
scheduler. The task never moves: the robot or the manual reply finishes it.
"""
import os
from datetime import datetime, timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.models import Alert, MasarRequest, RobotDefinition, Task
from app.services import notify
from app.services.agent_steps import record_agent_step
from app.services.handoff import set_case_state, touch
from app.services.masar_work import READ, set_fields
from app.timeutil import utc_now

ALERT_DAYS, ESCALATE_DAYS = 3, 7
WAIT_TOOL = "masar_wait"
WAITING_AR = "في انتظار إفادة مسار منذ {days} أيام"
ALERT_AR = "لم تصل إفادة الإخلاء لطلب مسار رقم {no} منذ {days} أيام"
ESCALATED_AR = "لم تصل إفادة الإخلاء لطلب مسار رقم {no} منذ {days} أيام؛ صُعِّدت الحالة"


def thresholds() -> tuple[int, int]:
    """(alert days, escalation days) from env, 1–30 each, escalation after the alert;
    the defaults when unset or out of bounds."""
    try:
        alert = int(os.getenv("MASAR_REPLY_ALERT_DAYS") or ALERT_DAYS)
        escalate = int(os.getenv("MASAR_REPLY_ESCALATE_DAYS") or ESCALATE_DAYS)
    except ValueError:
        return ALERT_DAYS, ESCALATE_DAYS
    if not (1 <= alert < escalate <= 30):
        return ALERT_DAYS, ESCALATE_DAYS
    return alert, escalate


def _request(session: Session, task: Task) -> MasarRequest | None:
    """The case's Masar request when the task is a waiting reply step."""
    if task.state != "pending" or task.step.type != "robot":
        return None
    # Any reply robot of the tenant marks the step, also a disabled one: the request still
    # waits and must still be watched while an admin has the robot off.
    reply_steps: set[str] = set(session.scalars(select(RobotDefinition.step_key).where(
        RobotDefinition.tenant_id == task.tenant_id, RobotDefinition.action == READ,
        RobotDefinition.mode == "batch")))
    if task.step.key not in reply_steps:
        return None
    return session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == task.tenant_id, MasarRequest.case_id == task.case_id,
        MasarRequest.state == "opened")).first()


def waiting_ar(task: Task, now: datetime | None = None) -> str | None:
    """«في انتظار إفادة مسار منذ N أيام» for a waiting reply step, else None."""
    session = object_session(task)
    request = _request(session, task) if session is not None else None
    if request is None:
        return None
    return WAITING_AR.format(days=max(0, ((now or utc_now()) - request.opened_at).days))


def apply_wait(session: Session, task: Task, now: datetime) -> int | None:
    """Act on the highest stage reached and not acted on; seconds to the next stage (None:
    not a waiting reply step, or no stage left). Flushes."""
    request = _request(session, task)
    if request is None:
        return None
    alert, escalate = thresholds()
    days = (now - request.opened_at).days
    reached = 2 if days >= escalate else 1 if days >= alert else 0
    if reached > (task.sla_stage or 0):
        _act(session, task, request, reached, days, now)
        set_fields(task, sla_stage=reached)
        touch(session, task)
    stage = task.sla_stage or 0
    if stage >= 2:
        return None
    due = request.opened_at + timedelta(days=alert if stage == 0 else escalate)
    return max(int((due - now).total_seconds()) + 1, 1)


def _act(session: Session, task: Task, request: MasarRequest, stage: int, days: int,
         now: datetime) -> None:
    manager = notify.escalation_target(session, task)
    text = (ALERT_AR if stage == 1 else ESCALATED_AR).format(no=request.request_no, days=days)
    session.add(Alert(tenant_id=task.tenant_id, asset_id=task.case.asset_id,
                      level="warn" if stage == 1 else "escalate", message=text))
    if stage == 1:
        notify.queue(session, task, "reminder", [manager], now)
    else:
        set_case_state(session, task.case, "escalated")
        notify.queue(session, task, "escalated", [manager, notify.manager_of(session, task)],
                     now)
    record_agent_step(session, str(task.tenant_id), cast(int, task.case_id), tool=WAIT_TOOL,
                      summary_ar=text,
                      decision="info" if stage == 1 else "handoff_human", confidence=1.0,
                      task_id=cast(int, task.id), at=now, commit=False)
