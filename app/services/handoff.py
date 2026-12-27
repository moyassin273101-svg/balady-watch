"""Hand-offs (DESIGN §2): a step the agent or a robot could not finish goes to a person, and
the person's answer is recorded as a human decision that replaced the agent's.

The human task of a hand-off is the checked task itself (docs/DECISIONS.md 2026-12-08). A
person (the assignee with tasks:complete, or tasks:complete_escalated) closes it with close_handoff(): a note is mandatory, the evidence too when the step
needs it, and the decision is written to agent_steps and audit_log under the person's name."""
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Case, Document, Task, User
from app.services import audit, notify, renewal_status
from app.services.access import Principal
from app.services.agent_steps import record_agent_step
from app.services.assignment import default_assignee
from app.services.events import emit
from app.timeutil import utc_now

# DESIGN §2: a human task goes to the branch's officer, or to the licensing manager.
HANDOFF_ROLES: tuple[str, ...] = ("branch_officer", "licensing_manager")
# A person's own submission, a robot's work and an outage go to the licensing manager.
REVIEW_ROLES: tuple[str, ...] = ("licensing_manager",)
HANDOFF_SLA_MINUTES = 24 * 60
HUMAN_TOOL = "human_decision"
MAX_NOTE = 2000


class HandoffError(Exception):
    """A refused hand-off action: Arabic message and the HTTP status P2.5 answers with."""

    def __init__(self, message: str, status: int = 409, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def set_case_state(session: Session, case: Case, state: str) -> None:
    if case.state != state:
        case.state = state
        emit(session, case.tenant_id, case.id, "case")


def touch(session: Session, task: Task) -> None:
    """Flush the task and queue its change for the live stream."""
    session.flush()
    emit(session, task.tenant_id, task.case_id, "task", {"task_id": task.id})


def hand_to_human(session: Session, task: Task, reason: str, confidence: float,
                  now: datetime | None = None, roles: Sequence[str] | None = None) -> Task:
    """Give the task to a person with the reason. By default an agent_check step goes to the
    branch's officer (or the licensing manager) as `assigned`; any other step (a person's
    own submission, a robot step) goes to the licensing manager as `escalated`. With nobody
    to assign it is unassigned and `escalated`. Flushes."""
    at = now or utc_now()
    agent_step = task.step.type == "agent_check"
    wanted = roles or (HANDOFF_ROLES if agent_step else REVIEW_ROLES)
    person = default_assignee(session, task.tenant_id, wanted, task.case.asset.branch)
    task.assignee_id = person.id if person is not None else None    # never a stale one
    task.state = "assigned" if agent_step and person is not None else "escalated"
    task.assigned_at = at
    task.due_at = at + timedelta(minutes=task.step.sla_minutes or HANDOFF_SLA_MINUTES)
    task.check_result = {"ok": False, "reason": reason, "handoff": True,
                         "confidence": confidence}
    task.sla_stage = 0                       # a new assignment: its SLA starts again
    set_case_state(session, task.case, "waiting_human")
    touch(session, task)
    notify.assigned(session, task, at)
    return task


def escalate_to_manager(session: Session, task: Task) -> User | None:
    """The task turns red and moves to the licensing manager (DESIGN §5: 150% of the SLA,
    or returned twice); it stays with its assignee when there is none. Flushes."""
    manager = default_assignee(session, task.tenant_id, REVIEW_ROLES, task.case.asset.branch)
    task.state = "escalated"
    if manager is not None:
        task.assignee_id = manager.id
        task.assignee = manager
    set_case_state(session, task.case, "escalated")
    session.flush()
    return manager


def is_handoff(task: Task) -> bool:
    return bool((task.check_result or {}).get("handoff")) and task.state in (
        "assigned", "escalated")


def handed_task(session: Session, principal: Principal, task_id: int) -> Task:
    """The handed-off task the caller may close, its rows locked: 404 out of scope, 409 not
    a hand-off (any more), 403 neither its assignee nor a manager of an escalated one."""
    tid = principal.tenant_id
    task = session.scalars(
        select(Task).join(Case, Task.case_id == Case.id).join(Asset, Case.asset_id == Asset.id)
        .where(Task.tenant_id == tid, Case.tenant_id == tid, Asset.tenant_id == tid,
               Task.id == task_id)).first()
    branch_id = task.case.asset.branch_id if task is not None else None
    if task is None or not principal.can("cases", "read", branch_id):
        raise HandoffError("هذه المهمة غير موجودة", 404)
    # The case and task rows locked and read again: one decision per hand-off, and none on
    # a case that a cancellation or a closure ended first.
    fresh = {"populate_existing": True}
    session.scalars(select(Case).where(Case.tenant_id == tid, Case.id == task.case_id)
                    .with_for_update().execution_options(**fresh)).one()
    task = session.scalars(select(Task).where(Task.tenant_id == tid, Task.id == task.id)
                           .with_for_update().execution_options(**fresh)).one()
    if not is_handoff(task) or task.case.state not in ACTIVE_CASE_STATES:
        raise HandoffError("هذه المهمة غير محوّلة إلى شخص")
    mine = (task.assignee_id == principal.user_id
            and principal.can("tasks", "complete", branch_id))
    manager = (task.state == "escalated"
               and principal.can("tasks", "complete_escalated", branch_id))
    if not mine and not manager:
        raise HandoffError("هذه المهمة غير مسندة إليك", 403)
    return task


def check_evidence(session: Session, task: Task, evidence_file_id: int | None) -> int | None:
    file_id = evidence_file_id or task.evidence_file_id
    if file_id is None:
        if task.step.requires_evidence:
            raise HandoffError("هذه الخطوة تتطلب إرفاق إثبات", 422)
        return None
    doc = session.scalars(select(Document).where(
        Document.tenant_id == task.tenant_id, Document.id == file_id,
        Document.case_id == task.case_id)).first()
    if doc is None:
        raise HandoffError("يجب أن يكون الإثبات من مستندات الحالة نفسها", 422)
    return file_id


def close_handoff(session: Session, principal: Principal, task_id: int, note: str,
                  evidence_file_id: int | None = None, now: datetime | None = None,
                  outcome: str | None = None, new_expiry: date | None = None) -> Task:
    """A person closes a handed-off task: a human decision instead of the agent's. The note
    (the reason) is mandatory, and the evidence when the step requires it; a step with
    outcomes needs one. `new_expiry`: the license's new expiry date, on a staged license
    download closed by hand. Writes the decision to agent_steps (live) and audit_log with
    the person's name. Commits."""
    from app.services.outcomes import validate_outcome  # outcomes imports this module
    at = now or utc_now()
    task = handed_task(session, principal, task_id)
    chosen = validate_outcome(task.step, outcome)
    reason = (note or "").strip()
    if not reason:
        raise HandoffError("اكتب سبب القرار أو ملاحظة", 422)
    if len(reason) > MAX_NOTE:
        raise HandoffError("الملاحظة أطول من الحد المسموح", 422)
    file_id = check_evidence(session, task, evidence_file_id)
    from app.services.stage_gate import require  # stage_gate imports this module
    expiry = require(session, task, file_id, at, new_expiry)   # staged: never without proof
    before = {"state": task.state, "check_result": task.check_result}
    # Shown to every viewer of the case: a name, never the email address.
    name = (principal.display_name or "").strip() or f"مستخدم رقم {principal.user_id}"
    task.state, task.note, task.evidence_file_id = "done", reason, file_id
    task.outcome = chosen  # type: ignore[assignment]  # untyped Column (mypy baseline)
    task.completed_by, task.completed_at = principal.user_id, at
    given = {"new_expiry_date": expiry} if expiry else {}   # renewal.new_expiry reads it
    task.check_result = {"ok": True, "reason": reason, "handoff": True, "decided_by": "human",
                         "decided_by_user_id": principal.user_id, "decided_by_name": name,
                         **given}
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    renewal_status.mark_submitted(session, task, at)       # a person submitted it by hand
    audit.record(session, task.tenant_id, audit.Actor(principal.email, principal.user_id),
                 "task.human_decision", "task", task.id, before=before,
                 after={"state": "done", "note": reason, "evidence_file_id": file_id,
                        "instead_of": "agent", "outcome": chosen,
                        "new_expiry_date": expiry})
    record_agent_step(
        session, task.tenant_id, task.case_id, tool=HUMAN_TOOL, decision="approved",
        summary_ar=f"قرار بشري بدل الوكيل — {name}: {reason[:200]}", confidence=1.0,
        task_id=task.id, output_json={"user_id": principal.user_id,
                                      "evidence_file_id": file_id}, at=at)
    return task
