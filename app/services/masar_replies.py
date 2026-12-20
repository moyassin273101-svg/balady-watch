"""Reply robot results (renewal v4 design §c, §d, §j.4): the evictions officer's answer to a
Masar request, or `no_reply`. Keyed by the request number; `work_id` and `claim_id` must
match the claimed reply task of that request. An unknown number is `unknown` (audited,
nothing touched), never a hint that another tenant has it.
"""
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, MasarRequest, RobotClient, Task
from app.services import audit
from app.services.masar_results import (
    REQUEST_NO,
    Invalid,
    actor,
    alert,
    check_claim,
    claimed_task,
    each,
    finish_task,
    log,
    release,
    run_row,
    timeline,
    verdict,
)
from app.services.masar_work import READ, set_fields
from app.timeutil import utc_now

LATE_AR = "وصلت الإفادة بعد إغلاق الحالة"
MAX_REPLY = 2000
OUTCOME = {True: "closure", False: "no_closure"}


def reply_results(session: Session, client: RobotClient, body: dict[str, Any],
                  now: datetime | None = None) -> list[dict[str, Any]]:
    at = now or utc_now()
    return each(session, body["items"], lambda i: _item(session, client, body, i, at))


def _answer(item: dict[str, Any]) -> tuple[bool, str | None, datetime]:
    closure = {"yes": True, "no": False}.get(item.get("closure"))  # type: ignore[arg-type]
    if closure is None:
        raise Invalid("closure: yes أو no")
    text = item.get("reply_text")
    if text is not None and (not isinstance(text, str) or len(text) > MAX_REPLY):
        raise Invalid("نص الإفادة حتى 2000 حرف")
    try:
        when = datetime.fromisoformat(str(item.get("replied_at") or ""))
    except ValueError:
        raise Invalid("replied_at: تاريخ ميلادي ISO 8601 مع فرق التوقيت") from None
    if when.tzinfo is None:
        raise Invalid("replied_at: تاريخ ميلادي ISO 8601 مع فرق التوقيت")
    return closure, text, when.astimezone(UTC).replace(tzinfo=None)


def _item(session: Session, client: RobotClient, body: dict[str, Any], item: dict[str, Any],
          at: datetime) -> dict[str, Any]:
    number = str(item.get("masar_request_no") or "")
    if not REQUEST_NO.match(number):
        raise Invalid("رقم طلب مسار غير صالح")
    status = item.get("status")
    if status not in ("done", "no_reply"):
        raise Invalid("الحالة done أو no_reply فقط")
    request = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == client.tenant_id, MasarRequest.request_no == number)).first()
    if request is None:
        log.warning("reply for an unknown Masar request from robot client %s", client.key)
        audit.record(session, client.tenant_id, actor(client), "masar.reply_refused",
                     "robot_client", client.id, after={"reason": "unknown_request"},
                     outcome="denied")
        return verdict(item, "unknown")
    answer = _answer(item) if status == "done" else None
    if request.state == "replied":
        return _repeat(session, client, request, item, answer)
    if request.case.state not in ACTIVE_CASE_STATES:
        return _late(session, client, request, item, answer)
    task = claimed_task(session, client, item.get("work_id"), body["claim_id"], at)
    if task is None or task.case_id != request.case_id or task.state != "pending":
        raise Invalid("work_id لا يخص طلب مسار هذا")
    check_claim(task, body["claim_id"], at)
    if answer is None:
        release(task)               # no answer yet: the normal state, not a failure
        return verdict(item, "acknowledged")
    return _record(session, client, body, request, task, item, answer, at)


def _store(request: MasarRequest, answer: tuple[bool, str | None, datetime]) -> None:
    set_fields(request, state="replied", closure=answer[0], reply_text=answer[1],
               replied_at=answer[2])


def _record(session: Session, client: RobotClient, body: dict[str, Any],
            request: MasarRequest, task: Task, item: dict[str, Any],
            answer: tuple[bool, str | None, datetime], at: datetime) -> dict[str, Any]:
    outcome = OUTCOME[answer[0]]
    allowed = task.step.outcomes
    if allowed and outcome not in allowed:
        raise Invalid("هذه الخطوة لا تقبل نتيجة الإفادة")
    run = run_row(session, client, task, READ, "done", body, item, at)
    _store(request, answer)
    request.reply_run_id = run.id
    finish_task(session, task, at, outcome)
    text = "إفادة الإخلاء: " + ("إغلاق الفرع" if answer[0] else "لا إغلاق")
    timeline(session, task, text, "info", {"run_id": run.id}, at)
    audit.record(session, task.tenant_id, actor(client), "masar.reply", "task", task.id,
                 after={"request_no": request.request_no, "closure": answer[0],
                        "run_id": run.id})
    return verdict(item, "recorded")


def _repeat(session: Session, client: RobotClient, request: MasarRequest,
            item: dict[str, Any], answer: tuple[bool, str | None, datetime] | None
            ) -> dict[str, Any]:
    if answer is None or answer[0] == request.closure:
        return verdict(item, "already_recorded")
    alert(session, request.case, f"وصلت لطلب مسار {request.request_no} إفادة مختلفة عن "
                                 "المسجّلة؛ راجع الطلب في مسار")
    audit.record(session, client.tenant_id, actor(client), "masar.reply_conflict",
                 "masar_request", request.id,
                 after={"recorded": request.closure, "reported": answer[0]}, outcome="denied")
    return verdict(item, "conflict", "سُجّلت لهذا الطلب إفادة مختلفة")


def _late(session: Session, client: RobotClient, request: MasarRequest, item: dict[str, Any],
          answer: tuple[bool, str | None, datetime] | None) -> dict[str, Any]:
    if answer is None:
        return verdict(item, "case_closed")
    _store(request, answer)
    set_fields(request, note=LATE_AR)
    audit.record(session, client.tenant_id, actor(client), "masar.reply_late",
                 "masar_request", request.id,
                 after={"request_no": request.request_no, "closure": answer[0]})
    if answer[0]:
        alert(session, request.case, f"{LATE_AR}: طلب مسار {request.request_no} أفاد بإغلاق الفرع")
    return verdict(item, "case_closed")
