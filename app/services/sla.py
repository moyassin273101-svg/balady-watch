"""SLA reminders and escalation of a person's task (DESIGN §5), run by the step engine:
the case workflow sleeps on a Temporal timer until the next stage and calls step_case(),
which calls apply_sla() for every open person task of the case.

| sla_ratio | stage | action |
| ≥ 0.5     | 1     | reminder to the assignee |
| ≥ 1.0     | 2     | reminder to the assignee + a copy to their direct manager |
| ≥ 1.5     | 3     | the task turns red (`escalated`) and moves to the licensing manager |

`tasks.sla_stage` remembers the stage reached, so a reminder is never sent twice. When the
worker was down past several stages, only the highest one is acted on.
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import ACTIONABLE_TASK_STATES, Task
from app.services import notify
from app.services.agent_steps import record_agent_step
from app.services.handoff import escalate_to_manager, touch

STAGES: tuple[tuple[float, int], ...] = ((0.5, 1), (1.0, 2), (1.5, 3))
PERSON_STEPS = ("human", "approval")
SLA_TOOL = "sla"
ESCALATED_AR = "المهمة \"{step}\" تجاوزت 150% من وقتها — صُعِّدت إلى مدير التراخيص"


def sla_ratio(task: Task, now: datetime) -> float | None:
    """(now − assigned_at) / (due_at − assigned_at); None without both dates."""
    if task.assigned_at is None or task.due_at is None or task.due_at <= task.assigned_at:
        return None
    return round((now - task.assigned_at) / (task.due_at - task.assigned_at), 3)


def sla_stage(ratio: float | None) -> int | None:
    """The stage a ratio has reached (0: none yet, 1-3: STAGES), None without an SLA. The
    API returns it so screens do not copy the limits."""
    if ratio is None:
        return None
    return max((stage for limit, stage in STAGES if ratio >= limit), default=0)


def in_sla(task: Task) -> bool:
    return (task.state in ACTIONABLE_TASK_STATES and task.step.type in PERSON_STEPS
            and task.assigned_at is not None and task.due_at is not None
            and task.due_at > task.assigned_at)


def apply_sla(session: Session, task: Task, now: datetime) -> int | None:
    """Act on the highest stage reached and not yet acted on. Returns the seconds until the
    next stage (None: no stage left or no SLA). Flushes."""
    if not in_sla(task):
        return None
    reached = sla_stage(sla_ratio(task, now) or 0.0) or 0
    if reached > (task.sla_stage or 0):
        _act(session, task, reached, now)
        task.sla_stage = reached
        touch(session, task)
    return _until_next(task, now)


def _act(session: Session, task: Task, stage: int, now: datetime) -> None:
    if stage == 1:
        notify.queue(session, task, "reminder", [task.assignee], now)
    elif stage == 2:
        notify.queue(session, task, "overdue",
                     [task.assignee, notify.manager_of(session, task)], now)
    else:
        previous = task.assignee
        manager = escalate_to_manager(session, task)
        notify.queue(session, task, "escalated", [manager, previous], now)
        record_agent_step(session, task.tenant_id, task.case_id, tool=SLA_TOOL,
                          summary_ar=ESCALATED_AR.format(step=task.step.name),
                          decision="handoff_human", confidence=1.0, task_id=task.id, at=now,
                          commit=False)


def _until_next(task: Task, now: datetime) -> int | None:
    span = task.due_at - task.assigned_at
    for limit, stage in STAGES:
        if stage > (task.sla_stage or 0):
            left = (task.assigned_at + timedelta(seconds=span.total_seconds() * limit)
                    - now).total_seconds()
            return max(int(left) + 1, 1)
    return None
