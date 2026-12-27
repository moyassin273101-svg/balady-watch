"""Stage 3 by hand (docs/features/renewal-stages-design.md §7): the Balady robot is off or
failed, a person submitted the renewal on Balady themselves and records the request number
with a screenshot. It is the same proof the robot gives, so the stage is proven the same
way; the hand-off is then closed as the person's decision (close_handoff: the assignee, or
tasks:complete_escalated on an escalated task; branch scope; audited). Commits.
"""
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Task
from app.services import audit
from app.services.access import Principal
from app.services.handoff import HandoffError, close_handoff, handed_task, is_handoff
from app.services.human_tasks import locked_task
from app.timeutil import as_utc, utc_now

SUBMIT_STEP = "submit_renewal"
SCREENSHOT_KIND = "portal_screenshot"
NOT_SUBMISSION_AR = "هذا الإجراء لخطوة تقديم طلب التجديد في حالة تجديد بالمراحل فقط"
WITH_ROBOT_AR = "ما زالت هذه الخطوة لدى الروبوت؛ يُسجَّل التقديم اليدوي بعد تحويلها إلى شخص"
WHEN_AR = "يجب ألا يكون وقت التقديم في المستقبل ولا قبل فتح الحالة"
SCREENSHOT_AR = "أرفق لقطة تقديم الطلب من مستندات الحالة نفسها (نوع المستند: لقطة البوابة)"
NOTE_AR = "قُدِّم طلب التجديد في بلدي يدويًا"


def record(session: Session, principal: Principal, task_id: int, portal_request_no: str,
           submitted_at: datetime, document_id: int, note: str | None = None,
           now: datetime | None = None) -> Task:
    """404 out of scope, 409 another step / not handed to a person / closed case, 403 not
    the caller's task, 422 a bad time or screenshot. Nothing is written before the caller
    is authorized."""
    at = now or utc_now()
    task = locked_task(session, principal, task_id)       # 404 scope, 409 closed; one at a time
    case = task.case
    if task.step.key != SUBMIT_STEP or task.step.stage is None:
        raise HandoffError(NOT_SUBMISSION_AR, 409)
    if not is_handoff(task):
        raise HandoffError(WITH_ROBOT_AR, 409)
    handed_task(session, principal, task_id)              # 403 before anything is written
    when = submitted_at.astimezone(UTC).replace(tzinfo=None)
    if not case.opened_at <= when <= at:
        raise HandoffError(WHEN_AR, 422)
    shot = session.scalars(select(Document.id).where(
        Document.tenant_id == task.tenant_id, Document.id == document_id,
        Document.case_id == case.id, Document.kind == SCREENSHOT_KIND)).first()
    if shot is None:
        raise HandoffError(SCREENSHOT_AR, 422)
    before = {"portal_request_no": case.portal_request_no}
    case.portal_request_no, case.portal_submitted_at = portal_request_no.strip(), when
    session.flush()
    audit.record(session, task.tenant_id, audit.Actor(principal.email, principal.user_id),
                 "case.portal_submission", "case", case.id, before=before,
                 after={"portal_request_no": case.portal_request_no, "task_id": task.id,
                        "submitted_at": as_utc(when).isoformat(), "document_id": document_id})
    return close_handoff(session, principal, task_id, (note or "").strip() or NOTE_AR,
                         document_id, at)
