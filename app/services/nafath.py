"""The Nafath approval during a robot run (robot contract §5, DESIGN §3 step 4; P2.5).

A portal login asks for Nafath on the phone of the account's Nafath owner. When the robot
reports `login_nafath_requested` (running), the adapter's `nafath_step` task is opened at
once for that owner (an email too, kind `nafath`), even while the robot step is still the
case's current step; the Nafath number goes into the task note. When the robot reports the
same step `success`, the platform closes that task itself (the login went through). The
engine skips a step that already has its task, so the Nafath step is not opened twice.
A later run of the robot that asks for Nafath again (a re-submission after a failed run)
opens a new Nafath task on purpose: the owner has to approve that login too.
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    OPEN_TASK_STATES,
    Case,
    PortalAccount,
    RobotRun,
    RobotRunStep,
    Task,
    TemplateStep,
    User,
)
from app.portals import adapter_for_kind
from app.services import audit, notify
from app.services.assignment import default_assignee
from app.services.handoff import touch

NAFATH_STEP = "login_nafath_requested"
DONE_NOTE_AR = "الروبوت أكّد إن موافقة نفاذ تمت"


def nafath_step(session: Session, case: Case) -> TemplateStep | None:
    adapter = adapter_for_kind(case.asset.kind)
    if adapter is None or adapter.nafath_step is None:
        return None
    return next((s for s in case.template.steps if s.key == adapter.nafath_step), None)


def owner_for(session: Session, case: Case, step: TemplateStep) -> User | None:
    """The Nafath owner of the case's portal account when `step` is the Nafath step."""
    adapter = adapter_for_kind(case.asset.kind)
    if adapter is None or adapter.nafath_step != step.key:
        return None
    account = session.scalars(select(PortalAccount).where(
        PortalAccount.tenant_id == case.tenant_id,
        PortalAccount.key == adapter.account.key)).first()
    owner = account.nafath_owner if account is not None else None
    return owner if owner is not None and owner.is_active else None


def on_robot_step(session: Session, run: RobotRun, step: RobotRunStep, at: datetime) -> None:
    """React to a robot step report; only the Nafath step matters here. Flushes."""
    if step.name != NAFATH_STEP or step.status not in ("running", "success"):
        return
    case = run.case
    template_step = nafath_step(session, case)
    if template_step is None:
        return
    task = session.scalars(select(Task).where(
        Task.tenant_id == case.tenant_id, Task.case_id == case.id,
        Task.step_id == template_step.id, Task.state.in_(OPEN_TASK_STATES))).first()
    if step.status == "running" and task is None:
        try:
            with session.begin_nested():      # the engine may open the step at the same time
                _open(session, run, template_step, step, at)
        except IntegrityError:
            pass                              # uq_tasks_open_step: it is open already
    elif (step.status == "success" and task is not None
          and (task.check_result or {}).get("nafath_run_id") == run.id):   # this run's task
        task.state, task.completed_at = "done", at
        task.note = f"{task.note}\n{DONE_NOTE_AR}" if task.note else DONE_NOTE_AR
        touch(session, task)
        audit.record(session, task.tenant_id, audit.SYSTEM, "task.nafath_confirmed", "task",
                     task.id, after={"state": "done", "robot_run_id": run.id})


def _open(session: Session, run: RobotRun, template_step: TemplateStep, step: RobotRunStep,
          at: datetime) -> Task:
    case = run.case
    person = owner_for(session, case, template_step) or (
        default_assignee(session, case.tenant_id, [template_step.default_role],
                         case.asset.branch) if template_step.default_role else None)
    number = (step.data or {}).get("nafath_number")
    task = Task(tenant_id=case.tenant_id, case_id=case.id, step_id=template_step.id,
                state="assigned" if person is not None else "escalated",
                assignee_id=person.id if person is not None else None, assigned_at=at,
                note=f"رقم نفاذ: {number}" if number else None,
                check_result={"nafath_run_id": run.id})
    if template_step.sla_minutes:
        task.due_at = at + timedelta(minutes=template_step.sla_minutes)
    session.add(task)
    touch(session, task)
    if person is not None:
        notify.queue(session, task, "nafath", [person], at)
    else:
        notify.queue(session, task, "escalated", [notify.escalation_target(session, task)], at)
    return task
