"""The step engine (DESIGN §2, P2.4): what moves a case from one template step to the next.

The Temporal workflow (workflows/case.py) holds the case and calls step_case() as an
activity whenever something on the case changed. step_case() does every transition the
database alone can decide, idempotently, and answers what the case waits for:

- no open task → the next template step gets its task (a person's step is assigned to the
  step's default role on the branch, with the SLA as due date); no step left → the case is
  closed;
- an agent_check step, or a robot's work, that the agent rejected → a person takes it
  (owner, 2026-12-08: no automatic robot re-run);
- a task the agent can check now (and no robot run of it unfinished) → "check": the
  workflow runs the Renewal Agent (agents.renewal.run_check) as another activity;
- anything else (a robot step waiting for its operator, a person's task, a robot run in
  progress, the backoff after a model failure) → "wait".

Nothing here talks to Temporal, so the rules are unit-tested on SQLite.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_CASE_STATES,
    ACTIVE_RUN_STATUSES,
    OPEN_TASK_STATES,
    AgentStep,
    Case,
    RobotRun,
    Task,
    TemplateStep,
)
from app.services import (
    audit,
    expiry_missing,
    masar_wait,
    nafath,
    notify,
    outcomes,
    renewal,
    sla,
    stage_gate,
)
from app.services.agent_checks import CheckError, checkable_task
from app.services.agent_steps import record_agent_step
from app.services.assignment import default_assignee
from app.services.events import emit
from app.services.handoff import (
    HANDOFF_ROLES,
    REVIEW_ROLES,
    hand_to_human,
    is_handoff,
    set_case_state,
    touch,
)
from app.services.robot_definitions import linked_robot
from app.services.robot_guards import dependency_guard
from app.templates import EXPIRING
from app.timeutil import utc_now

PERSON_STEPS: tuple[str, ...] = ("human", "approval")
ENGINE_TOOL = "workflow"
# After a failed model call the agent check is tried again this much later (not at once:
# the failure's own event would wake the workflow straight away).
MODEL_RETRY_SECONDS = 5 * 60
NO_ROBOT_AR = ("لا يوجد روبوت مفعَّل مربوط بهذه الخطوة؛ تُنفَّذ يدويًا في الخطوة التالية: "
               "{next}")
REJECTED_AR = "رفض الوكيل هذه الخطوة: {reason}. تلزم مراجعة وقرار من شخص"


@dataclass(frozen=True)
class Next:
    """What the case's workflow does next."""
    action: str                      # "check" | "wait" | "closed"
    task_id: int | None = None
    wait_seconds: int | None = None  # a timer; None = until the case changes


def find_case(session: Session, tenant_id: str, case_id: int) -> Case | None:
    return session.scalars(select(Case).where(Case.tenant_id == tenant_id,
                                              Case.id == case_id)).first()


def current_task(session: Session, case: Case) -> Task | None:
    """The case's open task with the lowest step seq (the step it is on)."""
    open_ = [t for t in case.tasks if t.state in OPEN_TASK_STATES]
    return min(open_, key=lambda t: (t.step.seq, t.id)) if open_ else None


def next_step(case: Case) -> TemplateStep | None:
    """The first template step that has no task yet (cancelled tasks do not count)."""
    taken = {t.step_id for t in case.tasks if t.state != "cancelled"}
    return next((s for s in sorted(case.template.steps, key=lambda s: s.seq)
                 if s.id not in taken), None)


def start_task(session: Session, case: Case, step: TemplateStep, at: datetime) -> Task:
    """The task of a step that starts now. A person's step goes to its default role on the
    branch, else the licensing manager (unassigned only when neither exists); the SLA sets
    the due date. Flushes."""
    task = Task(tenant_id=case.tenant_id, case_id=case.id, step_id=step.id, state="pending")
    if step.type in PERSON_STEPS:
        person = nafath.owner_for(session, case, step) or (
            # nobody holds the role on the branch: the licensing manager, never no one
            default_assignee(session, case.tenant_id, [step.default_role, *REVIEW_ROLES],
                             case.asset.branch) if step.default_role else None)
        task.state, task.assigned_at = "assigned", at
        task.assignee_id = person.id if person is not None else None
    if step.sla_minutes:
        task.due_at = at + timedelta(minutes=step.sla_minutes)
    session.add(task)
    case.tasks.append(task)
    touch(session, task)
    if step.type in PERSON_STEPS:
        notify.assigned(session, task, at)
    set_case_state(session, case, "waiting_human" if step.type in PERSON_STEPS
                   else "in_progress")
    return task


def _unserved(session: Session, case: Case, task: Task) -> bool:
    """A robot step of a suspended/cancelled case that waits for a robot nobody linked (or
    one that was disabled since): nothing would ever run it."""
    if (case.trigger == EXPIRING or task.step.type != "robot" or task.state != "pending"
            or linked_robot(session, case) is not None):
        return False
    return session.scalars(select(RobotRun.id).where(
        RobotRun.tenant_id == case.tenant_id, RobotRun.task_id == task.id)).first() is None


def _skip_unserved(session: Session, case: Case, task: Task, at: datetime) -> Task | None:
    """The robot step becomes the person's work: it is skipped with the reason on the
    timeline, and the next step (a person's, by the adapter's rule) starts. Flushes."""
    step = task.step
    task.state, task.completed_at = "skipped", at
    session.flush()
    follow = next_step(case)
    record_agent_step(session, case.tenant_id, case.id, tool=ENGINE_TOOL, task_id=task.id,
                      summary_ar=NO_ROBOT_AR.format(next=follow.name if follow else "—"),
                      decision="info", confidence=1.0, at=at, commit=False)
    audit.record(session, case.tenant_id, audit.SYSTEM, "task.skip", "task", task.id,
                 before={"state": "pending"},
                 after={"state": "skipped", "reason": "no_robot_linked", "case_id": case.id,
                        "step": step.key})
    emit(session, case.tenant_id, case.id, "task", {"task_id": task.id})
    return start_task(session, case, follow, at) if follow is not None else None


def close_case(session: Session, case: Case, at: datetime) -> None:
    """Every step is done: the asset takes the renewed license's expiry, and the case is
    closed. A renewal without a readable expiry marks the license (expiry_missing). A case
    an outcome ended (cases.outcome) expects no renewed license. Flushes."""
    ended = case.outcome is not None
    renewed = None if ended else renewal.apply_new_expiry(session, case, at)
    before = {"state": case.state}
    case.state, case.closed_at = "closed", at
    if renewed is None and case.trigger == EXPIRING and not ended:  # after: audit "closed"
        expiry_missing.mark(session, case, at)
    audit.record(session, case.tenant_id, audit.SYSTEM, "case.close", "case", case.id,
                 before=before, after={"state": "closed", "asset_id": case.asset_id,
                                       "outcome": case.outcome})
    session.flush()
    emit(session, case.tenant_id, case.id, "case")


def _hand_rejected(session: Session, task: Task, at: datetime) -> None:
    """The agent rejected an agent_check step or a robot's work: a person takes it with the
    agent's reason (agent_check → branch officer, robot → licensing manager)."""
    reason = REJECTED_AR.format(reason=(task.check_result or {}).get("reason") or "بدون سبب")
    roles = HANDOFF_ROLES if task.step.type == "agent_check" else REVIEW_ROLES
    hand_to_human(session, task, reason, 1.0, at, roles=roles)
    record_agent_step(session, task.tenant_id, task.case_id, tool=ENGINE_TOOL,
                      summary_ar=reason, decision="handoff_human", confidence=1.0,
                      task_id=task.id, at=at, commit=False)


def _run_open(session: Session, task: Task) -> bool:
    return session.scalars(select(RobotRun.id).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first() is not None


def _model_backoff(session: Session, task: Task, at: datetime) -> int | None:
    """Seconds left before the agent may check the task again after a model failure."""
    last = session.scalars(select(AgentStep).where(
        AgentStep.tenant_id == task.tenant_id, AgentStep.task_id == task.id)
        .order_by(AgentStep.id.desc())).first()
    if last is None or last.decision != "retry" or "error" not in (last.output_json or {}):
        return None
    left = MODEL_RETRY_SECONDS - (at - last.at).total_seconds()
    return int(left) + 1 if left > 0 else None


def _waits_or_checks(session: Session, task: Task, at: datetime) -> Next:
    try:
        checkable_task(session, task.tenant_id, task.id)
    except CheckError:
        return Next("wait", task.id)
    if _run_open(session, task):
        return Next("wait", task.id)
    backoff = _model_backoff(session, task, at)
    if backoff is not None:
        return Next("wait", task.id, backoff)
    return Next("check", task.id)


def step_case(session: Session, tenant_id: str, case_id: int,
              now: datetime | None = None) -> Next:
    """Advance the case as far as the database allows and say what it waits for.
    Idempotent: a second call with nothing changed changes nothing. Commits. When another
    attempt started the same step first (uq_tasks_open_step), it re-reads and goes on from
    that task instead of failing."""
    try:
        return _step(session, tenant_id, case_id, now)
    except IntegrityError as e:
        if not _is_open_step_conflict(e):
            raise                          # FK/CHECK failures are bugs, not a lost race
        session.rollback()
        # One re-read. A second conflict in a row is raised on purpose: the step_case
        # activity retries it (STEP_RETRY lists no non-retryable error types).
        return _step(session, tenant_id, case_id, now)


def _is_open_step_conflict(error: IntegrityError) -> bool:
    """True only for uq_tasks_open_step (Postgres names the index; SQLite names the
    columns in "UNIQUE constraint failed: tasks.case_id, tasks.step_id")."""
    diag = getattr(error.orig, "diag", None)
    if diag is not None and getattr(diag, "constraint_name", None):
        return diag.constraint_name == "uq_tasks_open_step"
    return "UNIQUE constraint failed: tasks.case_id, tasks.step_id" in str(error.orig)


def _step(session: Session, tenant_id: str, case_id: int, now: datetime | None) -> Next:
    at = now or utc_now()
    case = find_case(session, tenant_id, case_id)
    if case is None or case.state not in ACTIVE_CASE_STATES:
        return Next("closed")
    task = current_task(session, case)
    if task is None:
        if outcomes.apply_branch(session, case, at) is outcomes.Branch.STUCK:
            session.commit()
            return Next("wait")
        step = next_step(case)
        held = stage_gate.hold(session, case, step, at)    # v5: no stage left unproven
        if held is not None:
            session.commit()
            return Next("wait", int(held.id))
        if step is None:
            stage_gate.archive(session, case, at)
            close_case(session, case, at)
            session.commit()
            return Next("closed")
        task = start_task(session, case, step, at)
    if _unserved(session, case, task):
        task = _skip_unserved(session, case, task, at)
        if task is None:
            close_case(session, case, at)
            session.commit()
            return Next("closed")
    if dependency_guard(session, task, at) is not None:     # the submission waits for a person
        session.commit()
        return Next("wait", task.id)
    if (task.state == "rejected" and task.step.type in ("agent_check", "robot")
            and not is_handoff(task)):
        _hand_rejected(session, task, at)
        session.commit()
        return Next("wait", task.id)
    sla_wait = _apply_sla(session, case, at)
    session.commit()
    nxt = _waits_or_checks(session, task, at)
    if nxt.action == "wait" and sla_wait is not None:
        return replace(nxt, wait_seconds=min(sla_wait, nxt.wait_seconds or sla_wait))
    return nxt


def _apply_sla(session: Session, case: Case, at: datetime) -> int | None:
    """SLA reminders/escalation of every open person task, and the waiting stages of a
    Masar reply step (masar_wait); seconds to the next stage."""
    open_ = [t for t in case.tasks if t.state in OPEN_TASK_STATES]
    waits = [sla.apply_sla(session, t, at) for t in open_]
    waits += [masar_wait.apply_wait(session, t, at) for t in open_]
    return min((w for w in waits if w is not None), default=None)
