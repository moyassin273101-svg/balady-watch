"""Platform rules around robot runs that neither the operator nor the agent can skip
(docs/rpa/BALADY_ROBOT_CONTRACT.md §1, docs/DECISIONS.md 2026-12-08):

- No blind re-submission. After a `submit_renewal` run that was launched and did not finish
  `done` (tab closed, timeout, any failure), nobody knows whether the portal got the
  request. The next run of that step is therefore `check_status`, and only after it
  answered may `submit_renewal` run again.
- After MAX_FAILED_RUNS failed runs of one task the task is escalated to a person."""
from collections.abc import Iterable, Mapping
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_RUN_STATUSES, OPEN_TASK_STATES, RobotDefinition, RobotRun, Task
from app.services.agent_steps import record_agent_step
from app.services.handoff import REVIEW_ROLES, hand_to_human, is_handoff
from app.services.robot_errors import RobotError

MAX_FAILED_RUNS = 3
FAILED_STATUSES: tuple[str, ...] = ("failed", "expired")
SUBMIT, STATUS = "submit_renewal", "check_status"
GUARD_TOOL = "robot_guard"


def failed_runs(runs: Iterable[RobotRun]) -> int:
    return sum(1 for r in runs if r.status in FAILED_STATUSES)


def needs_status_check(session: Session, task: Task) -> bool:
    """True when the case's last submission attempt has an unknown outcome and no status
    check has answered since. `REQUEST_NOT_FOUND` is an answer too: nothing was submitted."""
    runs = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.case_id == task.case_id,
        RobotRun.action.in_((SUBMIT, STATUS))).order_by(RobotRun.id.desc())).all()
    for run in runs:
        if run.status in ACTIVE_RUN_STATUSES:
            continue
        if run.action == STATUS:
            if run.status == "done" or run.error_code == "REQUEST_NOT_FOUND":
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
        raise RobotError("المهمة دي اتصعّدت لإنسان، مفيش تشغيل روبوت قبل قراره", 409)
    definition = definitions.get(task.step.key)
    if definition is None or definition.action != SUBMIT:
        return definition
    if not needs_status_check(session, task):
        return definition
    status = next((d for d in definitions.values() if d.action == STATUS), None)
    if status is None:
        raise RobotError("لازم التأكد من حالة الطلب على البوابة قبل تقديم جديد، ومفيش "
                         "روبوت متابعة متعرّف", 409)
    return status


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
    reason = (f"الروبوت فشل {failed} مرات (آخر سبب: {run.error_code or run.status})؛ "
              "المهمة محتاجة متابعة يدوية")
    hand_to_human(session, task, reason, 1.0, at, roles=REVIEW_ROLES)
    record_agent_step(session, run.tenant_id, run.case_id, tool=GUARD_TOOL, summary_ar=reason,
                      decision="handoff_human", confidence=1.0, task_id=task.id,
                      output_json={"run_id": run.id, "failed_runs": failed}, at=at,
                      commit=False)
    return True
