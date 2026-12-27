"""Agent checks (DESIGN §2 "حدود الـ Agent"): everything the Renewal Agent may change in the
platform. The agent (agents/renewal/) calls these and nothing else, so its limits are here:
a verdict on the task being checked, a robot run for the step's own robot, and a hand-off to a
person. There is no payment, no accepted terms and no delete in this module."""
from datetime import datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, ACTIVE_RUN_STATUSES, Case, RobotRun, Task
from app.services import audit, notify, renewal_status, robots
from app.services.handoff import escalate_to_manager, set_case_state, touch
from app.services.handoff import hand_to_human as hand_to_human  # the agent's hand-off
from app.services.robot_guards import MAX_FAILED_RUNS, failed_runs, next_definition
from app.timeutil import utc_now

# A person's submission is returned to them this many times, then it is escalated.
MAX_REJECTIONS = 2
_CHECK_STATES: dict[str, tuple[str, ...]] = {
    "agent_check": ("pending", "checking"),
    "human": ("submitted", "checking"),     # a person's step that has a check strategy
    "robot": ("checking",),                 # a robot's finished work (robots.finish_run)
}


class CheckError(Exception):
    """The check cannot run or the action is refused. `message` is Arabic."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def is_agent_step(task: Task) -> bool:
    return task.step.type == "agent_check"


def checkable_task(session: Session, tenant_id: str, task_id: int) -> Task:
    """The task, when the agent may check it now: an agent_check step that is waiting, a
    person's submitted step that has a check strategy, or a robot step whose run finished,
    in a case that still runs."""
    task = session.scalars(
        select(Task).join(Case, Task.case_id == Case.id)
        .where(Task.tenant_id == tenant_id, Case.tenant_id == tenant_id,
               Task.id == task_id)).first()
    if task is None:
        raise CheckError("هذه المهمة غير موجودة")
    if task.case.state not in ACTIVE_CASE_STATES:
        raise CheckError("هذه الحالة مغلقة")
    kind = task.step.type
    if kind not in _CHECK_STATES or (kind == "human" and not task.step.check_strategy):
        raise CheckError("هذه الخطوة لا تخضع لتحقق الوكيل")
    if task.state not in _CHECK_STATES[kind]:
        raise CheckError("هذه المهمة لا تنتظر تحققًا")
    return task


def claim_check(session: Session, task: Task, now: datetime, lease: timedelta) -> bool:
    """Take the task for one check: a single atomic UPDATE, so of two callers only one
    gets True. A claim older than `lease` belongs to a check that died and may be taken.
    The winner's task is `checking`. Commits (the claim must be visible to the other)."""
    states = _CHECK_STATES[task.step.type]
    taken = session.execute(
        update(Task).where(
            Task.tenant_id == task.tenant_id, Task.id == task.id, Task.state.in_(states),
            Task.case_id.in_(select(Case.id).where(      # closed meanwhile: no claim
                Case.tenant_id == task.tenant_id, Case.state.in_(ACTIVE_CASE_STATES))),
            or_(Task.check_claimed_at.is_(None), Task.check_claimed_at <= now - lease))
        .values(check_claimed_at=now, state="checking")
        .execution_options(synchronize_session=False)).rowcount
    if taken != 1:
        session.rollback()
        return False
    session.refresh(task)
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    session.commit()
    return True


def release_check(session: Session, task: Task, claimed_at: datetime) -> None:
    """Give back the claim taken at `claimed_at`, whatever the outcome was. Anything left
    uncommitted (an error mid-check) is rolled back first. A claim that another check took
    over after the lease is not touched. Commits."""
    session.rollback()
    session.execute(
        update(Task).where(Task.tenant_id == task.tenant_id, Task.id == task.id,
                           Task.check_claimed_at == claimed_at)
        .values(check_claimed_at=None).execution_options(synchronize_session=False))
    session.commit()
    session.refresh(task)


def task_runs(session: Session, task: Task) -> list[RobotRun]:
    """The task's robot runs, newest first."""
    return list(session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id)
        .order_by(RobotRun.id.desc())).all())


def request_agent_run(session: Session, task: Task, now: datetime | None = None,
                      by: audit.Actor | None = None) -> RobotRun:
    """Queue the robot of the task's own step (the agent cannot choose another robot or
    action). Returns the unfinished run when there is one. The run waits for the account
    lock and for the robot operator like any other (attended, DESIGN §8). `by`: a person
    asked for a new reading (proof_recheck): the run is theirs, and it is queued even
    after the failed-run limit, which stops the agent, never a person. Flushes."""
    at = now or utc_now()
    tid = task.tenant_id
    if not is_agent_step(task):
        raise CheckError("طلب الروبوت متاح لخطوات تحقق الوكيل فقط")
    try:        # the same guards as the operator's button (robot_guards)
        definition = next_definition(
            session, task, robots.case_definitions(session, task.case))
    except robots.RobotError as e:
        raise CheckError(e.message) from e
    if definition is None:
        raise CheckError("لا يوجد روبوت معرَّف لهذه الخطوة")
    runs = task_runs(session, task)
    active = next((r for r in runs if r.status in ACTIVE_RUN_STATUSES), None)
    if active is not None:
        return active
    if by is None and failed_runs(runs) >= MAX_FAILED_RUNS:
        raise CheckError("فشل الروبوت في هذه المهمة أكثر من الحد المسموح")
    try:
        account = robots.account_by_key(session, tid, definition.account_key)
    except robots.RobotError as e:
        raise CheckError(e.message) from e
    run = RobotRun(tenant_id=tid, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=definition.id, portal_account_id=account.id,
                   action=definition.action, mode=definition.mode,
                   provider=definition.provider, status="queued",
                   requested_by=by.user_id if by is not None else None,
                   created_at=at)
    try:
        with session.begin_nested():
            session.add(run)
            session.flush()
    except IntegrityError as e:            # a parallel check queued it first
        raise CheckError("يوجد تشغيل جارٍ بالفعل لهذه المهمة") from e
    robots.acquire(session, run, at)
    robots.emit_run(session, run)
    robots.audit_run(session, run, by or audit.AGENT, "start")
    return run


def pass_check(session: Session, task: Task, reason: str, now: datetime | None = None) -> None:
    """The check passed: the task is done. Flushes."""
    task.state = "done"
    task.completed_at = now or utc_now()
    task.check_result = {"ok": True, "reason": reason}
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    renewal_status.mark_submitted(session, task, task.completed_at)


def restart_sla(task: Task, at: datetime) -> None:
    """The task is back with a person: a fresh assignment for the SLA stages."""
    task.assigned_at, task.sla_stage = at, 0
    if task.step.sla_minutes:
        task.due_at = at + timedelta(minutes=task.step.sla_minutes)


def fail_check(session: Session, task: Task, reason: str, now: datetime | None = None) -> None:
    """The check failed. A person's submission goes back to them (`rejected`), and after
    MAX_REJECTIONS it is `escalated`; either way its SLA starts again, so the person has
    the step's full time to fix it. An agent_check step or a robot's work is `rejected`
    with the reason; the workflow engine (P2.4) decides what follows. Flushes."""
    task.attempts = (task.attempts or 0) + 1
    task.check_result = {"ok": False, "reason": reason}
    if task.step.type != "human":          # agent_check, or a robot's work
        task.state = "rejected"
    else:
        previous = task.assignee
        restart_sla(task, now or utc_now())
        if task.attempts >= MAX_REJECTIONS:
            escalate_to_manager(session, task)
            notify.queue(session, task, "escalated", [task.assignee, previous])
        else:
            task.state = "rejected"
            set_case_state(session, task.case, "waiting_human")
            notify.queue(session, task, "returned", [task.assignee])
    touch(session, task)
