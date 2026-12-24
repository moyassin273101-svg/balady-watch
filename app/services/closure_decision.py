"""The licensing manager's closure decision (renewal v4 PR 4b): Masar said the branch is
being closed, so the license is moved to another branch (`transfer`) or cancelled
(`cancel`). `POST /tasks/{task_id}/closure-decision`.

One transaction: the license changes (audited before/after), the task finishes with its
outcome, the outcome ends the case (outcomes.apply_branch → END) and the case closes
without a renewal (engine.close_case). A transfer keeps the license's number, dates and
history; only its branch changes, and the old branch is not deactivated. Both branches must
be in the caller's scope; a target out of scope or another tenant's is the same 404. A
target that already has a current license of the same kind is a 409 (one current license
per branch and kind). Commits.
"""
from datetime import datetime
from typing import cast

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Alert, Asset, Branch, Case, Task, Violation
from app.services import audit, outcomes, renewal_status
from app.services.access import Principal
from app.services.handoff import MAX_NOTE, HandoffError, touch
from app.services.human_tasks import _allowed, locked_task
from app.services.masar_results import timeline
from app.services.masar_work import set_fields
from app.timeutil import utc_now

STEP = "closure_decision"
DECIDE_STATES = ("assigned", "escalated")
NOT_WAITING_AR = "هذه المهمة ليست بانتظار قرار الإغلاق"
TARGET_AR = "الفرع المنقول إليه غير موجود"
SAME_AR = "اختر فرعًا غير فرع الترخيص الحالي"
INACTIVE_AR = "الفرع المنقول إليه غير نشط"
TAKEN_AR = "للفرع المنقول إليه ترخيص حالي من النوع نفسه"
REASON_AR = f"سبب الإلغاء مطلوب (حتى {MAX_NOTE} حرف)"
CANCELLED_AR = "أُلغي الترخيص بقرار الإغلاق: {reason}"


def decide(session: Session, principal: Principal, task_id: int, decision: str,
           target_branch_id: int | None = None, reason: str | None = None,
           now: datetime | None = None) -> Task:
    """Transfer or cancel, then close the case. 404 out of scope, 403 not the caller's,
    409 not waiting for the decision / target taken or inactive, 422 missing input."""
    at = now or utc_now()
    task = locked_task(session, principal, task_id)     # 404 scope, 409 closed; one at a time
    if task.step.key != STEP or task.state not in DECIDE_STATES:
        raise HandoffError(NOT_WAITING_AR, 409)
    _allowed(principal, task, "closure_decisions", "decide")
    asset = task.case.asset
    actor = audit.Actor(principal.email, principal.user_id)
    if decision == "transfer":
        note = _transfer(session, principal, asset, target_branch_id, actor)
    else:
        note = _cancel(session, asset, reason, actor, at)
    set_fields(task, state="done", outcome=decision, note=note, completed_at=at,
               completed_by=principal.user_id)
    touch(session, task)
    timeline(session, task, f"قرار الإغلاق: {note}", "info", {"decision": decision}, at)
    audit.record(session, principal.tenant_id, actor, "case.closure_decision", "task",
                 cast(int, task.id), after={"decision": decision, "asset_id": asset.id})
    _close(session, task.case, at)
    session.commit()
    return task


def _transfer(session: Session, principal: Principal, asset: Asset,
              target_branch_id: int | None, actor: audit.Actor) -> str:
    if target_branch_id is None:
        raise HandoffError("اختر الفرع المنقول إليه", 422)
    tid = principal.tenant_id
    target = session.scalars(select(Branch).where(
        Branch.tenant_id == tid, Branch.id == target_branch_id)
        .with_for_update()).first()     # two transfers into one branch: one at a time
    if target is None or not principal.can("closure_decisions", "decide",
                                                 cast(int, target.id)):
        raise HandoffError(TARGET_AR, 404)
    if target.id == asset.branch_id:
        raise HandoffError(SAME_AR, 422)
    if not target.is_active:
        raise HandoffError(INACTIVE_AR, 409)
    taken = session.scalars(select(Asset.id).where(
        Asset.tenant_id == tid, Asset.branch_id == target.id, Asset.kind == asset.kind,
        Asset.superseded_at.is_(None), Asset.id != asset.id,
        Asset.status != "cancelled")).first()          # a cancelled license holds no place
    if taken is not None:
        raise HandoffError(TAKEN_AR, 409)
    before = {"branch_id": asset.branch_id}
    set_fields(asset, branch_id=target.id)
    # Its violations follow it: their branch is the read scope (app/services/violations.py).
    session.execute(update(Violation).where(Violation.tenant_id == tid,
                                            Violation.asset_id == asset.id)
                    .values(branch_id=target.id))
    session.flush()
    audit.record(session, tid, actor, "asset.transfer", "asset", cast(int, asset.id),
                 before=before, after={"branch_id": target.id})
    return f"نُقل الترخيص إلى فرع {target.name}"


def _cancel(session: Session, asset: Asset, reason: str | None, actor: audit.Actor,
            at: datetime) -> str:
    text = (reason or "").strip()
    if not text or len(text) > MAX_NOTE:
        raise HandoffError(REASON_AR, 422)
    before = {"status": asset.status, "status_reason": asset.status_reason}
    renewal_status.leave_renewal(asset)
    set_fields(asset, status="cancelled", status_reason=text)
    session.add(Alert(tenant_id=asset.tenant_id, asset_id=asset.id, level="info",
                      message=CANCELLED_AR.format(reason=text), created_at=at))
    audit.record(session, str(asset.tenant_id), actor, "asset.status", "asset",
                 cast(int, asset.id), before=before,
                 after={"status": "cancelled", "status_reason": text,
                        "by": "closure_decision"})
    return f"أُلغي الترخيص: {text}"


def _close(session: Session, case: Case, at: datetime) -> None:
    """The outcome ends the case (END): close it now, in this transaction."""
    from app.services.engine import close_case  # engine imports the task services
    session.flush()
    session.refresh(case)
    if outcomes.apply_branch(session, case, at) is not outcomes.Branch.END:
        raise HandoffError(NOT_WAITING_AR, 409)
    close_case(session, case, at)
