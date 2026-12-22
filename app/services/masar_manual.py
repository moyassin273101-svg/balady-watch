"""The licensing manager records the evictions officer's reply by hand (renewal v4 PR 4b):
`POST /tasks/{task_id}/masar-reply`, when the reply robot cannot read it (Masar down, the
reply came by letter) or the case was escalated after 7 days without one.

The same rules as the robot's reply (masar_replies): the request must be open on the case;
the same answer again is `already_recorded`; another answer is a 409 (an alert asks for a
check in Masar); a closed case is a 409. `replied_at` is a Gregorian time with its offset,
not before the request was opened and not in the future. The reply finishes the task with
its outcome (closure / no_closure), so the engine branches on it; audited with the user as
the actor. Commits.
"""
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MasarRequest, Task
from app.services import audit
from app.services.access import Principal
from app.services.handoff import HandoffError
from app.services.human_tasks import locked_task
from app.services.masar_replies import MAX_REPLY, OUTCOME, SKEW, WHEN_AR
from app.services.masar_results import alert, finish_task, release, timeline
from app.services.masar_work import READ, set_fields, step_keys
from app.timeutil import utc_now

WAITING_STATES = ("pending", "escalated")
NOT_WAITING_AR = "هذه المهمة ليست بانتظار إفادة مسار"
NO_REQUEST_AR = "لا يوجد طلب مسار مفتوح لهذه الحالة"
CONFLICT_AR = "سُجّلت لهذا الطلب إفادة مختلفة؛ راجع الطلب في مسار"
TEXT_AR = f"نص الإفادة حتى {MAX_REPLY} حرف"


def record_reply(session: Session, principal: Principal, task_id: int, closure: bool,
                 reply_text: str | None, replied_at: datetime,
                 now: datetime | None = None) -> tuple[Task, str]:
    """(task, "recorded" | "already_recorded"). 404 out of scope, 403 without
    masar_replies:record on the branch, 409 not a waiting reply step / no request / another
    answer / closed case, 422 bad text or time."""
    at = now or utc_now()
    task = locked_task(session, principal, task_id)     # 404 scope, 409 closed; one at a time
    if not principal.can("masar_replies", "record", task.case.asset.branch_id):
        raise HandoffError("غير مسموح لك بتسجيل إفادة مسار", 403)
    tid = principal.tenant_id
    if task.step.key not in step_keys(session, tid, READ):   # also with the robot off
        raise HandoffError(NOT_WAITING_AR, 409)
    request = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == tid, MasarRequest.case_id == task.case_id)
        .with_for_update()).first()        # two replies at once: the second sees the first
    if request is None:
        raise HandoffError(NO_REQUEST_AR, 409)
    text = (reply_text or "").strip() or None
    if text is not None and len(text) > MAX_REPLY:
        raise HandoffError(TEXT_AR, 422)
    when = replied_at.astimezone(UTC).replace(tzinfo=None)
    if not request.opened_at - SKEW <= when <= at + SKEW:
        raise HandoffError(WHEN_AR, 422)
    actor = audit.Actor(principal.email, principal.user_id)
    if request.state == "replied":
        return task, _repeat(session, tid, actor, request, closure)
    if task.state not in WAITING_STATES:
        raise HandoffError(NOT_WAITING_AR, 409)
    outcome = OUTCOME[closure]
    if task.step.outcomes and outcome not in task.step.outcomes:
        raise HandoffError("هذه الخطوة لا تقبل نتيجة الإفادة", 409)
    set_fields(request, state="replied", closure=closure, reply_text=text, replied_at=when)
    release(task)                                   # a robot's lease ends: it is answered
    set_fields(task, completed_by=principal.user_id, check_result=None)
    finish_task(session, task, at, outcome)
    timeline(session, task, "إفادة الإخلاء (سجّلها مدير التراخيص): "
             + ("إغلاق الفرع" if closure else "لا إغلاق"), "info", {"manual": True}, at)
    audit.record(session, tid, actor, "masar.reply", "task", cast(int, task.id),
                 after={"request_no": request.request_no, "closure": closure,
                        "manual": True})
    session.commit()
    return task, "recorded"


def _repeat(session: Session, tid: str, actor: audit.Actor, request: MasarRequest,
            closure: bool) -> str:
    if closure == request.closure:
        return "already_recorded"
    alert(session, request.case, f"أُدخلت لطلب مسار {request.request_no} إفادة مختلفة عن "
                                 "المسجّلة؛ راجع الطلب في مسار")
    audit.record(session, tid, actor, "masar.reply_conflict", "masar_request",
                 cast(int, request.id),
                 after={"recorded": request.closure, "reported": closure, "manual": True},
                 outcome="denied")
    session.commit()
    raise HandoffError(CONFLICT_AR, 409)
