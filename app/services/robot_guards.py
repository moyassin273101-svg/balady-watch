"""Platform rules around robot runs that neither the operator nor the agent can skip
(docs/rpa/BALADY_ROBOT_CONTRACT.md §1, docs/DECISIONS.md 2026-12-08):

- No blind re-submission. After a `submit_renewal` run that was launched and did not finish
  `done` (tab closed, timeout, any failure), nobody knows whether the portal got the
  request. The next run of that step is therefore `check_status`. Only `REQUEST_NOT_FOUND`
  (nothing was submitted) allows `submit_renewal` again; a status check that finds the
  request hands the step to a person, with the request number, and never re-submits.
- After MAX_FAILED_RUNS failed runs of one task the task is escalated to a person.
- A result in another contract version (ROBOT_CONTRACT_MISMATCH) goes to a person at once.
- Dependencies before the submission (owner, 2026-12-17: the robot submits first, the
  requirements check is this guard). The submission robot does not run while the branch's
  Civil Defense certificate is not valid or ends before the Balady license
  (app/rules.py check_dependencies): the engine hands the step to a person with the reason
  in Arabic (dependency_guard), and a run is refused meanwhile (next_definition).
- The submission step's run that finished `done` makes the license in_renewal
  (app/services/renewal_status.py).
- One live launch of a robot process per portal account (owner, 2026-12-30). A run that was
  launched (a browser tab or a robot console holds its tokens) and is still ready or running
  is never launched again: a second launch would start a second job of the same process
  beside the first. The server decides; the web's Web Lock only saves the request
  (launch_refusal, robot_console.claim_launch)."""
from collections.abc import Iterable, Mapping
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import rules
from app.models import (
    ACTIVE_RUN_STATUSES,
    LOCK_STATUSES,
    OPEN_TASK_STATES,
    RobotDefinition,
    RobotRun,
    Task,
)
from app.services import renewal_status
from app.services.agent_steps import record_agent_step
from app.services.handoff import HANDOFF_ROLES, REVIEW_ROLES, hand_to_human, is_handoff
from app.services.robot_console import TAKEN_AR
from app.services.robot_errors import RobotError
from app.templates import EXPIRING

MAX_FAILED_RUNS = 3
FAILED_STATUSES: tuple[str, ...] = ("failed", "expired")
SUBMIT, STATUS = "submit_renewal", "check_status"
GUARD_TOOL = "robot_guard"
CONTRACT_MISMATCH = "ROBOT_CONTRACT_MISMATCH"
LIVE_AR = ("بدأ تشغيل هذا الروبوت بالفعل على هذا الحساب من صفحة أخرى أو من جهاز الروبوت؛ "
           "لا يُشغَّل مرة ثانية قبل أن ينتهي التشغيل الجاري أو يُلغى")
LIVE_CODE = "run_already_live"
DEPENDENCY_AR = "لا يُشغَّل روبوت تقديم التجديد قبل معالجة المتطلبات: {issues}"


def _nothing_submitted(run: RobotRun) -> bool:
    """A status check's answer "no such request": an answer, not a failure of the robot."""
    return run.action == STATUS and run.error_code == "REQUEST_NOT_FOUND" and is_gate_run(run)


def failed_runs(runs: Iterable[RobotRun]) -> int:
    return sum(1 for r in runs if r.status in FAILED_STATUSES and not _nothing_submitted(r))


def needs_status_check(session: Session, task: Task) -> bool:
    """True when the case's last submission attempt has an unknown outcome and no status
    check has since proved that nothing was submitted (`REQUEST_NOT_FOUND`). A status check
    that found the request does not clear it: see after_finish()."""
    runs = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.case_id == task.case_id,
        RobotRun.action.in_((SUBMIT, STATUS))).order_by(RobotRun.id.desc())).all()
    for run in runs:
        if run.status in ACTIVE_RUN_STATUSES:
            continue
        if run.action == STATUS:
            if run.error_code == "REQUEST_NOT_FOUND":
                return False
        elif run.status == "done":
            return False
        elif run.launched_at is not None:       # it may have reached the portal
            return True
    return False


def next_definition(session: Session, task: Task,
                    definitions: Mapping[str, RobotDefinition]) -> RobotDefinition | None:
    """The robot the next run of the task must use: the step's own, or the status check
    when a submission has to be verified first. Refuses an escalated task."""
    if is_handoff(task):
        raise RobotError("صُعِّدت هذه المهمة إلى شخص، ولا يُشغَّل الروبوت قبل قراره", 409)
    blockers = submit_blockers(task)
    if blockers:
        raise RobotError(DEPENDENCY_AR.format(issues="؛ ".join(blockers)), 409)
    definition = definitions.get(task.step.key)
    if definition is None or definition.action != SUBMIT:
        return definition
    if not needs_status_check(session, task):
        return definition
    status = next((d for d in definitions.values() if d.action == STATUS), None)
    if status is None:
        raise RobotError("يجب التأكد من حالة الطلب على البوابة قبل تقديم جديد، ولا يوجد "
                         "روبوت متابعة معرَّف", 409)
    return status


def live_launch(session: Session, run: RobotRun) -> RobotRun | None:
    """The launched run that holds the run's portal account with the same robot process
    (ready or running, its tokens with a tab or a console): the run itself once it was
    launched, or the account's current run. Tenant-scoped; None when there is none."""
    return session.scalars(select(RobotRun).join(
        RobotDefinition, RobotDefinition.id == RobotRun.robot_definition_id).where(
        RobotRun.tenant_id == run.tenant_id, RobotDefinition.tenant_id == run.tenant_id,
        RobotRun.portal_account_id == run.portal_account_id,
        RobotDefinition.uipath_process_name == run.definition.uipath_process_name,
        RobotRun.status.in_(LOCK_STATUSES), RobotRun.launched_at.is_not(None))
        .order_by(RobotRun.id)).first()


def launch_refusal(session: Session, run: RobotRun) -> RobotError:
    """Why a launch the platform did not grant is refused (409): the process is already
    live on the account (LIVE_CODE, with the live run's id), or the run is not ready. A
    run that is over is only "not ready", whatever runs on its account now. The run is
    read again first: it may have ended between the caller's read and the lost claim."""
    session.refresh(run)
    live = live_launch(session, run)
    if live is None or run.status not in ACTIVE_RUN_STATUSES:
        return RobotError(TAKEN_AR, 409, int(run.id))
    return RobotError(LIVE_AR, 409, int(live.id), code=LIVE_CODE)


def after_finish(session: Session, run: RobotRun, at: datetime) -> None:
    """The guards' part of finishing a run (called by robots.finish_run). Flushes."""
    if run.error_code == CONTRACT_MISMATCH:
        contract_mismatch(session, run, at)
    elif run.status in FAILED_STATUSES:
        escalate_failed(session, run, at)
    elif run.status == "done" and run.action == STATUS and is_gate_run(run):
        request_found(session, run, at)
    elif run.status == "done" and not is_gate_run(run):
        renewal_status.mark_submitted(session, run.task, at, run.id)   # submitted: in_renewal


def submit_blockers(task: Task) -> list[str]:
    """Why the renewal's submission robot may not run now (Arabic), or []."""
    if task.step.key != SUBMIT or task.case.trigger != EXPIRING:
        return []
    return rules.check_dependencies(task.case.asset)


def dependency_guard(session: Session, task: Task, at: datetime) -> str | None:
    """Before the submission robot runs: when submit_blockers() finds a problem, the step
    goes to a person (the branch officer, else the licensing manager) with the reason, on
    the live panel too. Returns the reason, or None. Not once the robot started or
    submitted (a run of the step's own robot open or done). Flushes (the caller commits)."""
    if task.state not in OPEN_TASK_STATES or is_handoff(task):
        return None
    blockers = submit_blockers(task)
    if not blockers or any(not is_gate_run(r) for r in session.scalars(select(RobotRun).where(
            RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id,
            RobotRun.status.in_((*ACTIVE_RUN_STATUSES, "done"))))):
        return None
    reason = DEPENDENCY_AR.format(issues="؛ ".join(blockers))
    hand_to_human(session, task, reason, 1.0, at, roles=HANDOFF_ROLES)
    record_agent_step(session, task.tenant_id, task.case_id, tool=GUARD_TOOL,
                      summary_ar=reason, decision="handoff_human", confidence=1.0,
                      task_id=task.id, output_json={"issues": blockers}, at=at,
                      commit=False)
    return reason


def awaits_check(run: RobotRun) -> bool:
    """A finished run whose task now waits for the agent's check: the step's own robot, on
    an open task that was not handed to a person meanwhile (a hand-off stays with them)."""
    task = run.task
    return not is_gate_run(run) and task.state in OPEN_TASK_STATES and not is_handoff(task)


def is_gate_run(run: RobotRun) -> bool:
    """A run of another step's robot on this task: the status check before a submission."""
    return run.definition.step_key != run.task.step.key


def request_found(session: Session, run: RobotRun, at: datetime) -> None:
    """The status check found a request on the portal after a submission of unknown
    outcome: the application exists, so nothing is submitted again. A person takes the
    step, with the request number. Flushes."""
    task = run.task
    if task.state not in OPEN_TASK_STATES or is_handoff(task):
        return
    number = str((run.result_json or {}).get("request_number") or "").strip()[:64]
    reason = (f"الطلب موجود على البوابة{' برقم ' + number if number else ''} بعد تقديم "
              "نتيجته غير مؤكدة؛ لن يُقدَّم مرة أخرى. راجع الطلب والفاتورة وأكمل الخطوة")
    _escalate(session, run, reason, {"run_id": run.id, "request_number": number}, at)


def _escalate(session: Session, run: RobotRun, reason: str, output: dict[str, object],
              at: datetime) -> None:
    hand_to_human(session, run.task, reason, 1.0, at, roles=REVIEW_ROLES)
    record_agent_step(session, run.tenant_id, run.case_id, tool=GUARD_TOOL, summary_ar=reason,
                      decision="handoff_human", confidence=1.0, task_id=run.task.id,
                      output_json=output, at=at, commit=False)


def button(session: Session, task: Task, definitions: Mapping[str, RobotDefinition]
           ) -> tuple[RobotDefinition | None, bool]:
    """What the "تشغيل الروبوت" button of an open task stands for: the robot its next run
    would use (the status check when one is due), and False when the guards would refuse
    the run (the task is with a person)."""
    try:
        return next_definition(session, task, definitions), True
    except RobotError:
        return definitions.get(task.step.key), False


def contract_mismatch(session: Session, run: RobotRun, at: datetime) -> None:
    """The robot speaks another contract version: its result was not used, and no retry
    helps until the robot (or the platform) is updated. A person takes the step. Flushes."""
    task = run.task
    if task.state not in OPEN_TASK_STATES or is_handoff(task):
        return
    reason = (f"أرسل الروبوت نتيجة بإصدار عقد {run.contract_version} مختلف عن المنصة؛ النتيجة "
              "لم تُسجَّل وتتطلب تحديث الروبوت. راجع الخطوة على البوابة يدويًا")
    _escalate(session, run, reason, {"run_id": run.id, "error_code": CONTRACT_MISMATCH,
                                     "contract_version": run.contract_version,
                                     "robot_version": run.robot_version}, at)


def escalate_failed(session: Session, run: RobotRun, at: datetime) -> bool:
    """Called when a run failed or expired: at MAX_FAILED_RUNS failures the task goes to
    the licensing manager with the reason, and the decision shows on the live panel.
    Flushes (the caller commits)."""
    task = run.task
    if task.state not in OPEN_TASK_STATES or is_handoff(task):
        return False
    failed = failed_runs(session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == run.tenant_id, RobotRun.task_id == task.id)).all())
    if failed < MAX_FAILED_RUNS:
        return False
    reason = (f"فشل الروبوت {failed} مرات (آخر سبب: {run.error_code or run.status})؛ "
              "المهمة تحتاج إلى متابعة يدوية")
    _escalate(session, run, reason, {"run_id": run.id, "failed_runs": failed}, at)
    return True
