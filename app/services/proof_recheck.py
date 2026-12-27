"""The way out of a stage that waits for a robot's reading (renewal v5, stage 4).

A handed-off step whose proof only the robot can give (stage_proof.ROBOT_ONLY_KINDS: the
Nafath reading) cannot be closed by a person while the reading is missing, and the robot is
never run on a handed-off task. recheck() gives the step back to the agent: the hand-off is
cleared, the task is `pending` again and a new run of the step's own robot is queued here,
in the same transaction (the person approved in Nafath in the meantime). The agent would
not ask for one itself: it reads the latest finished run, and it stops after three failed
runs. When the new run finishes the agent checks the step as usual: an approved reading
passes it, anything else hands it to a person again. With the reading already stored
nothing is re-read: the person closes the task as usual.

Who: the person who may close the hand-off (handoff.handed_task: its assignee, or
tasks:complete_escalated on an escalated one; branch scope). Audited (`task.proof_recheck`)
and shown on the live panel. Commits.
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import Task
from app.services import agent_checks, audit, stage_proof
from app.services.access import Principal
from app.services.agent_steps import record_agent_step
from app.services.handoff import HandoffError, handed_task, set_case_state, touch
from app.services.human_tasks import locked_task
from app.timeutil import utc_now

RECHECK_TOOL = "proof_recheck"
NOT_ROBOT_PROOF_AR = "إعادة القراءة متاحة لخطوة إثباتها قراءة الروبوت من البوابة فقط"
STORED_AR = "قراءة الروبوت مخزَّنة بالفعل؛ أغلق المهمة بزر «تم التنفيذ» مع ذكر السبب"
SUMMARY_AR = "أُعيدت الخطوة إلى الروبوت لإعادة القراءة من البوابة — {name}"


def recheck(session: Session, principal: Principal, task_id: int,
            now: datetime | None = None) -> Task:
    """404 out of scope, 409 a closed case / not a hand-off / not a robot-only proof / the
    reading is already stored / no robot can read it now, 403 not the caller's task.
    Nothing is changed when it is refused."""
    at = now or utc_now()
    locked_task(session, principal, task_id)              # 404 scope, 409 closed; row locks
    task = handed_task(session, principal, task_id)       # 409 not a hand-off, 403 not theirs
    step = task.step
    kinds = [k for k in list(step.proof or ()) if k in stage_proof.ROBOT_ONLY_KINDS]
    if step.stage is None or step.type != "agent_check" or not kinds:
        raise HandoffError(NOT_ROBOT_PROOF_AR, 409)
    ev = stage_proof.load(session, task.case)
    lacking = stage_proof.missing(stage_proof.step_items(ev, step))
    if not any(k in lacking for k in kinds):
        raise HandoffError(STORED_AR, 409)
    before = {"state": task.state, "assignee_id": task.assignee_id,
              "check_result": task.check_result}
    name = (principal.display_name or "").strip() or f"مستخدم رقم {principal.user_id}"
    task.state, task.check_result = "pending", None  # type: ignore[assignment]
    task.assignee_id = task.assigned_at = None  # type: ignore[assignment]
    task.sla_stage = 0  # type: ignore[assignment]
    task.due_at = (at + timedelta(minutes=int(step.sla_minutes))  # type: ignore[assignment]
                   if step.sla_minutes else None)
    actor = audit.Actor(principal.email, principal.user_id)
    try:                                         # the robot is never run on a hand-off
        run = agent_checks.request_agent_run(session, task, at, by=actor)
    except agent_checks.CheckError as e:
        session.rollback()
        raise HandoffError(e.message, 409) from e
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    audit.record(session, task.tenant_id, actor, "task.proof_recheck", "task", task.id,
                 before=before, after={"state": "pending", "case_id": task.case_id,
                                       "missing": lacking, "robot_run_id": run.id})
    record_agent_step(session, str(task.tenant_id), int(task.case_id), tool=RECHECK_TOOL,
                      summary_ar=SUMMARY_AR.format(name=name), decision="info",
                      confidence=1.0, task_id=int(task.id), at=at,
                      output_json={"user_id": principal.user_id, "missing": lacking,
                                   "robot_run_id": run.id})
    return task
