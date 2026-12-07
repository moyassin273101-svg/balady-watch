"""Agent checks (DESIGN §2 "حدود الـ Agent"): everything the Renewal Agent may change in the
platform. The agent (agents/renewal/) calls these and nothing else, so its limits are here:
a verdict on the task being checked, a robot run for the step's own robot, and a hand-off to a
person. There is no payment, no accepted terms and no delete in this module."""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, ACTIVE_RUN_STATUSES, Case, RobotRun, Task
from app.services import robots
from app.services.assignment import default_assignee
from app.services.events import emit

# A person's submission is returned to them this many times, then it is escalated.
MAX_REJECTIONS = 2
# Robot runs the agent may request for one task (failed, expired or cancelled ones count).
MAX_AGENT_RUNS = 3
# DESIGN §2: a human task goes to the branch's officer, or to the licensing manager.
HANDOFF_ROLES: tuple[str, ...] = ("branch_officer", "licensing_manager")
# A person's own submission is reviewed by the licensing manager, not by its author.
REVIEW_ROLES: tuple[str, ...] = ("licensing_manager",)
HANDOFF_SLA_MINUTES = 24 * 60
_CHECK_STATES: dict[bool, tuple[str, ...]] = {
    True: ("pending", "checking"),          # an agent_check step
    False: ("submitted", "checking"),       # a person's step that the agent verifies
}


class CheckError(Exception):
    """The check cannot run or the action is refused. `message` is Arabic."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def is_agent_step(task: Task) -> bool:
    return task.step.type == "agent_check"


def checkable_task(session: Session, tenant_id: str, task_id: int) -> Task:
    """The task, when the agent may check it now: an agent_check step that is waiting, or a
    person's submitted step that has a check strategy, in a case that still runs."""
    task = session.scalars(
        select(Task).join(Case, Task.case_id == Case.id)
        .where(Task.tenant_id == tenant_id, Case.tenant_id == tenant_id,
               Task.id == task_id)).first()
    if task is None:
        raise CheckError("المهمة دي مش موجودة")
    if task.case.state not in ACTIVE_CASE_STATES:
        raise CheckError("الحالة دي مقفولة")
    agent_step = is_agent_step(task)
    if not agent_step and (task.step.type != "human" or not task.step.check_strategy):
        raise CheckError("الخطوة دي مالهاش تحقق من الـ Agent")
    if task.state not in _CHECK_STATES[agent_step]:
        raise CheckError("المهمة دي مش مستنية تحقق")
    return task


def _set_case_state(session: Session, case: Case, state: str) -> None:
    if case.state != state:
        case.state = state
        emit(session, case.tenant_id, case.id, "case")


def _touch(session: Session, task: Task) -> None:
    session.flush()
    emit(session, task.tenant_id, task.case_id, "task", {"task_id": task.id})


def start_check(session: Session, task: Task) -> None:
    """Mark the task as being verified. Flushes."""
    task.state = "checking"
    _set_case_state(session, task.case, "in_progress")
    _touch(session, task)


def task_runs(session: Session, task: Task) -> list[RobotRun]:
    """The task's robot runs, newest first."""
    return list(session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id)
        .order_by(RobotRun.id.desc())).all())


def request_agent_run(session: Session, task: Task, now: datetime | None = None) -> RobotRun:
    """Queue the robot of the task's own step (the agent cannot choose another robot or
    action). Returns the unfinished run when there is one. The run waits for the account
    lock and for the robot operator like any other (attended, DESIGN §8). Flushes."""
    at = now or datetime.utcnow()
    tid = task.tenant_id
    if not is_agent_step(task):
        raise CheckError("طلب الروبوت متاح لخطوات تحقق الـ Agent بس")
    definition = robots.definitions_by_step(session, tid, task.case.template.kind).get(
        task.step.key)
    if definition is None:
        raise CheckError("مفيش روبوت متعرّف للخطوة دي")
    runs = task_runs(session, task)
    active = next((r for r in runs if r.status in ACTIVE_RUN_STATUSES), None)
    if active is not None:
        return active
    if len(runs) >= MAX_AGENT_RUNS:
        raise CheckError("الروبوت اتطلب للمهمة دي أكتر من الحد المسموح")
    try:
        account = robots.account_by_key(session, tid, definition.account_key)
    except robots.RobotError as e:
        raise CheckError(e.message) from e
    run = RobotRun(tenant_id=tid, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=definition.id, portal_account_id=account.id,
                   action=definition.action, mode=definition.mode,
                   provider=definition.provider, requested_by=None, status="queued",
                   created_at=at)
    try:
        with session.begin_nested():
            session.add(run)
            session.flush()
    except IntegrityError as e:            # a parallel check queued it first
        raise CheckError("فيه تشغيلة شغالة بالفعل للمهمة دي") from e
    robots.acquire(session, run, at)
    robots.emit_run(session, run)
    return run


def hand_to_human(session: Session, task: Task, reason: str, confidence: float,
                  now: datetime | None = None) -> Task:
    """The human task of a hand-off: the checked task goes to a person with the reason.
    An agent_check step goes to the branch's officer (or the licensing manager) as
    `assigned`; a person's own submission goes to the licensing manager as `escalated`.
    With nobody to assign it stays unassigned and `escalated`. Flushes."""
    at = now or datetime.utcnow()
    agent_step = is_agent_step(task)
    person = default_assignee(session, task.tenant_id,
                              HANDOFF_ROLES if agent_step else REVIEW_ROLES,
                              task.case.asset.branch)
    if person is not None:
        task.assignee_id = person.id
    task.state = "assigned" if agent_step and person is not None else "escalated"
    task.assigned_at = at
    task.due_at = at + timedelta(minutes=task.step.sla_minutes or HANDOFF_SLA_MINUTES)
    task.check_result = {"ok": False, "reason": reason, "handoff": True,
                         "confidence": confidence}
    _set_case_state(session, task.case, "waiting_human")
    _touch(session, task)
    return task


def pass_check(session: Session, task: Task, reason: str, now: datetime | None = None) -> None:
    """The check passed: the task is done. Flushes."""
    task.state = "done"
    task.completed_at = now or datetime.utcnow()
    task.check_result = {"ok": True, "reason": reason}
    _set_case_state(session, task.case, "in_progress")
    _touch(session, task)


def fail_check(session: Session, task: Task, reason: str) -> None:
    """The check failed. A person's submission goes back to them (`rejected`), and after
    MAX_REJECTIONS it is `escalated`. An agent_check step is `rejected` with the reason;
    the workflow engine (P2.4) decides what follows. Flushes."""
    task.attempts = (task.attempts or 0) + 1
    task.check_result = {"ok": False, "reason": reason}
    if is_agent_step(task):
        task.state = "rejected"
    else:
        task.state = "escalated" if task.attempts >= MAX_REJECTIONS else "rejected"
        _set_case_state(session, task.case, "waiting_human")
    _touch(session, task)
