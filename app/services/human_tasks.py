"""A person finishes their task (docs/API_CONTRACT_P2.md, P2.5): "تم" on a human step
(POST /tasks/{id}/complete) and approve/reject on an approval (POST /tasks/{id}/decide).

- A human step with a check strategy becomes `submitted`: the case workflow wakes up (its
  task event goes through the outbox relay) and `agent_check` moves it to `done` or back to
  the person. Without a check strategy (e.g. the SADAD payment, checked by the next step)
  it is `done` at once.
- A handed-off task (the agent's, a robot's or an outage's) is closed by close_handoff():
  the reason is mandatory and it is recorded as a human decision instead of the agent's.
- A rejected approval goes to the licensing manager as an escalated hand-off with the
  reason (owner, 2026-12-08); they close it with their own reason.
Every change is written to audit_log and queued for the live stream. Commits.
"""
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Case, Task
from app.services import audit, stage_gate
from app.services.access import Principal
from app.services.agent_steps import record_agent_step
from app.services.assignment import default_assignee
from app.services.handoff import (
    MAX_NOTE,
    REVIEW_ROLES,
    HandoffError,
    check_evidence,
    close_handoff,
    hand_to_human,
    is_handoff,
    set_case_state,
    touch,
)
from app.services.outcomes import validate_outcome
from app.timeutil import utc_now

WORK_STATES = ("assigned", "rejected", "escalated")
DECIDE_STATES = ("assigned", "escalated")
APPROVAL_TOOL = "approval"
# A rejected approval needs an owner: the licensing manager, else a tenant admin.
REJECT_ROLES = (*REVIEW_ROLES, "admin")


def _task(session: Session, principal: Principal, task_id: int) -> Task:
    tid = principal.tenant_id
    task = session.scalars(
        select(Task).join(Case, Task.case_id == Case.id).join(Asset, Case.asset_id == Asset.id)
        .where(Task.tenant_id == tid, Case.tenant_id == tid, Asset.tenant_id == tid,
               Task.id == task_id)).first()
    if task is None or not principal.can("cases", "read", task.case.asset.branch_id):
        raise HandoffError("هذه المهمة غير موجودة", 404)
    if task.case.state not in ACTIVE_CASE_STATES:
        raise HandoffError("هذه الحالة مغلقة")
    return task


def locked_task(session: Session, principal: Principal, task_id: int) -> Task:
    """_task, then the case and task rows locked (FOR UPDATE) and read again: two actions on
    one task, or a closure that committed meanwhile, are seen before anything is written."""
    task = _task(session, principal, task_id)
    fresh = {"populate_existing": True}
    session.scalars(select(Case).where(Case.id == task.case_id).with_for_update()
                    .execution_options(**fresh)).one()
    task = session.scalars(select(Task).where(Task.id == task.id).with_for_update()
                           .execution_options(**fresh)).one()
    if task.case.state not in ACTIVE_CASE_STATES:
        raise HandoffError("هذه الحالة مغلقة")
    return task


def _allowed(principal: Principal, task: Task, resource: str, action: str) -> None:
    branch_id = task.case.asset.branch_id
    mine = task.assignee_id == principal.user_id and principal.can(resource, action, branch_id)
    manager = (task.state == "escalated" and principal.can(resource, action, branch_id)
               and principal.can("tasks", "complete_escalated", branch_id))
    if not mine and not manager:
        raise HandoffError("هذه المهمة غير مسندة إليك", 403)


def _note(note: str | None, required: bool) -> str | None:
    text = (note or "").strip() or None
    if required and text is None:
        raise HandoffError("اكتب السبب أو ملاحظة", 422)
    if text is not None and len(text) > MAX_NOTE:
        raise HandoffError("الملاحظة أطول من الحد المسموح", 422)
    return text


def _name(principal: Principal) -> str:
    return (principal.display_name or "").strip() or f"مستخدم رقم {principal.user_id}"


# Steps whose result carries more than an outcome (renewal v4): the Masar reply is stored
# on the Masar request, the closure decision moves or cancels the license. "تم" (also on an
# escalated task) would skip that, so it is refused (409).
OWN_ACTION_AR: dict[str, str] = {
    "masar_clearance_reply": "تُسجَّل إفادة الإخلاء من إجراء «تسجيل إفادة مسار» لا من «تم»",
    "closure_decision": "يُسجَّل قرار الإغلاق من إجراء «قرار الإغلاق» (نقل الرخصة أو "
                        "إلغاؤها) لا من «تم»",
}


def complete_task(session: Session, principal: Principal, task_id: int, note: str | None,
                  evidence_file_id: int | None, now: datetime | None = None,
                  outcome: str | None = None, new_expiry: date | None = None) -> Task:
    """"تم" on a person's task (see the module docstring). A step with outcomes needs one
    (outcomes.validate_outcome), and then a note saying why."""
    at = now or utc_now()
    task = _task(session, principal, task_id)
    if task.step.key in OWN_ACTION_AR:       # recorded by its own action, never by "تم"
        raise HandoffError(OWN_ACTION_AR[str(task.step.key)], 409)
    if is_handoff(task):
        return close_handoff(session, principal, task_id, note or "", evidence_file_id, at,
                             outcome=outcome, new_expiry=new_expiry)
    if task.step.type != "human":
        raise HandoffError("هذه الخطوة ليست مهمة بشرية — يُتخذ قرار الاعتماد من زر القرار")
    if task.state not in WORK_STATES:
        raise HandoffError("هذه المهمة لا تنتظر التنفيذ")
    _allowed(principal, task, "tasks", "complete")
    chosen = validate_outcome(task.step, outcome)
    text = _note(note, required=chosen is not None)
    file_id = check_evidence(session, task, evidence_file_id)
    stage_gate.require(session, task, file_id, at, new_expiry)   # staged: needs its proof
    before = {"state": task.state}
    checked = bool(task.step.check_strategy)
    task.state = "submitted" if checked else "done"
    task.note, task.evidence_file_id, task.outcome = text, file_id, chosen
    task.completed_by, task.completed_at = principal.user_id, at
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    audit.record(session, task.tenant_id, audit.Actor(principal.email, principal.user_id),
                 "task.complete", "task", task.id, before=before,
                 after={"state": task.state, "note": text, "evidence_file_id": file_id,
                        "outcome": chosen})
    session.commit()
    return task


def decide(session: Session, principal: Principal, task_id: int, decision: str,
           note: str | None, now: datetime | None = None) -> Task:
    """Approve or reject an approval step (a reason is required to reject)."""
    at = now or utc_now()
    task = _task(session, principal, task_id)
    if task.step.type != "approval":
        raise HandoffError("هذه الخطوة ليست اعتمادًا")
    if is_handoff(task):
        raise HandoffError("حُوِّل هذا الاعتماد إلى مدير التراخيص — يُغلق بزر «تم التنفيذ» مع ذكر السبب")
    if task.state not in DECIDE_STATES:
        raise HandoffError("هذا الاعتماد لا ينتظر قرارًا")
    _allowed(principal, task, "approvals", "decide")
    text = _note(note, required=decision == "reject")
    actor = audit.Actor(principal.email, principal.user_id)
    name = _name(principal)
    before = {"state": task.state}
    if decision == "approve":
        task.state, task.note = "done", text
        task.completed_by, task.completed_at = principal.user_id, at
        task.check_result = {"ok": True, "reason": text or "تم الاعتماد", "decided_by": "human",
                             "decided_by_user_id": principal.user_id, "decided_by_name": name}
        set_case_state(session, task.case, "in_progress")
        touch(session, task)
    else:
        if default_assignee(session, task.tenant_id, REJECT_ROLES,
                            task.case.asset.branch) is None:
            raise HandoffError("لا يوجد مدير تراخيص يستلم الاعتماد المرفوض — تواصل مع مدير النظام")
        task.note = text
        summary = f"رفض الاعتماد — {name}: {text}"
        hand_to_human(session, task, summary, 1.0, at, roles=REJECT_ROLES)
        record_agent_step(session, task.tenant_id, task.case_id, tool=APPROVAL_TOOL,
                          summary_ar=summary[:500], decision="rejected", confidence=1.0,
                          task_id=task.id, at=at, commit=False)
    audit.record(session, task.tenant_id, actor, f"task.{decision}", "task", task.id,
                 before=before, after={"state": task.state, "note": text})
    session.commit()
    return task
