"""Reply robot results (renewal v4 design §c, §d, §j.4; contract §2-§5): the evictions
officer's answer to a Masar request, or `no_reply`.

Every item names its `work_id` (a claimed reply task of the robot client's tenant) and the
`masar_request_no` of that task's case. Any other pair is `unknown`, audited as denied,
with nothing touched and nothing said about another case or tenant. `no_reply` is the normal
state of a request still waiting: `acknowledged`, the lease released, no attempt counted.
A request already answered needs no live claim: the first answer released it, so a repeat
is `already_recorded` and another `closure` is a `conflict` (as for opened requests).
"""
from datetime import UTC, datetime, timedelta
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
from app.services.masar_work import READ, definitions, set_fields
from app.timeutil import utc_now

LATE_AR = "وصلت الإفادة بعد إغلاق الحالة"
DATE_AR = "replied_at: تاريخ ميلادي كامل بصيغة ISO 8601 مع فرق التوقيت"
MAX_REPLY = 2000
SKEW = timedelta(minutes=5)              # the robot's clock may run a little ahead
WHEN_AR = "replied_at لا يكون في المستقبل ولا قبل فتح طلب مسار"
OUTCOME = {True: "closure", False: "no_closure"}
Answer = tuple[bool, str | None, datetime]


def reply_results(session: Session, client: RobotClient, body: dict[str, Any],
                  now: datetime | None = None) -> list[dict[str, Any]]:
    at = now or utc_now()
    return each(session, body["items"], lambda i: _item(session, client, body, i, at))


def replied_at(raw: object) -> datetime:
    """A full Gregorian ISO 8601 time with its offset, as naive UTC. A Hijri year (14xx),
    a date without a time or a time without an offset is refused."""
    if not isinstance(raw, str) or "T" not in raw:
        raise Invalid(DATE_AR)
    try:
        when = datetime.fromisoformat(raw)
    except ValueError:
        raise Invalid(DATE_AR) from None
    if when.tzinfo is None or not 2000 <= when.year <= 2100:
        raise Invalid(DATE_AR)
    return when.astimezone(UTC).replace(tzinfo=None)


def _answer(item: dict[str, Any]) -> Answer:
    closure = {"yes": True, "no": False}.get(str(item.get("closure")))
    if closure is None:
        raise Invalid("closure: yes أو no")
    text = item.get("reply_text")
    if text is not None and (not isinstance(text, str) or len(text) > MAX_REPLY):
        raise Invalid(f"نص الإفادة حتى {MAX_REPLY} حرف")
    return closure, text, replied_at(item.get("replied_at"))


def _unknown(session: Session, client: RobotClient, item: dict[str, Any],
             why: str) -> dict[str, Any]:
    log.warning("Masar reply refused for robot client %s: %s", client.key, why)
    audit.record(session, client.tenant_id, actor(client), "masar.reply_refused",
                 "robot_client", client.id, after={"reason": why}, outcome="denied")
    return verdict(item, "unknown")


def _item(session: Session, client: RobotClient, body: dict[str, Any], item: dict[str, Any],
          at: datetime) -> dict[str, Any]:
    status = item.get("status")
    if status not in ("done", "no_reply"):
        raise Invalid("الحالة done أو no_reply فقط")
    number = str(item.get("masar_request_no") or "")
    if not REQUEST_NO.match(number):
        raise Invalid("رقم طلب مسار غير صالح")
    task = claimed_task(session, client, item.get("work_id"))
    if task is None or task.step.key not in definitions(session, str(client.tenant_id), READ):
        return _unknown(session, client, item, "unknown_work")
    request = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == client.tenant_id,
        MasarRequest.case_id == task.case_id)).first()
    if request is None or request.request_no != number:
        return _unknown(session, client, item, "request_not_of_work")
    answer = _answer(item) if status == "done" else None
    if answer is not None and not request.opened_at - SKEW <= answer[2] <= at + SKEW:
        raise Invalid(WHEN_AR)
    if request.state == "replied":
        return _repeat(session, client, request, item, answer)
    check_claim(task, body["claim_id"], at)     # a late reply needs a live claim too
    if request.case.state not in ACTIVE_CASE_STATES:
        return _late(session, client, body, request, task, item, answer, at)
    if task.state != "pending":
        raise Invalid("مهمة قراءة الإفادة ليست بانتظار الروبوت")
    if answer is None:
        release(task)               # no answer yet: the normal state, not a failure
        return verdict(item, "acknowledged")
    return _record(session, client, body, request, task, item, answer, at)


def _store(request: MasarRequest, answer: Answer) -> None:
    set_fields(request, state="replied", closure=answer[0], reply_text=answer[1],
               replied_at=answer[2])


def _record(session: Session, client: RobotClient, body: dict[str, Any],
            request: MasarRequest, task: Task, item: dict[str, Any], answer: Answer,
            at: datetime) -> dict[str, Any]:
    outcome = OUTCOME[answer[0]]
    allowed = task.step.outcomes
    if allowed and outcome not in allowed:
        raise Invalid("هذه الخطوة لا تقبل نتيجة الإفادة")
    run = run_row(session, client, task, READ, "done", body, item, at)
    _store(request, answer)
    set_fields(request, reply_run_id=run.id)
    finish_task(session, task, at, outcome)
    text = "إفادة الإخلاء: " + ("إغلاق الفرع" if answer[0] else "لا إغلاق")
    timeline(session, task, text, "info", {"run_id": run.id}, at)
    audit.record(session, task.tenant_id, actor(client), "masar.reply", "task", task.id,
                 after={"request_no": request.request_no, "closure": answer[0],
                        "run_id": run.id})
    return verdict(item, "recorded")


def _repeat(session: Session, client: RobotClient, request: MasarRequest,
            item: dict[str, Any], answer: Answer | None) -> dict[str, Any]:
    if answer is None or answer[0] == request.closure:      # the same answer (closure)
        return verdict(item, "already_recorded")
    alert(session, request.case, f"وصلت لطلب مسار {request.request_no} إفادة مختلفة عن "
                                 "المسجّلة؛ راجع الطلب في مسار")
    audit.record(session, client.tenant_id, actor(client), "masar.reply_conflict",
                 "masar_request", request.id,
                 after={"recorded": request.closure, "reported": answer[0]}, outcome="denied")
    return verdict(item, "conflict", "سُجّلت لهذا الطلب إفادة مختلفة")


def _late(session: Session, client: RobotClient, body: dict[str, Any], request: MasarRequest,
          task: Task, item: dict[str, Any], answer: Answer | None,
          at: datetime) -> dict[str, Any]:
    """A reply after the case closed is kept for the record; nothing reopens. The lease is
    released either way."""
    release(task)
    if answer is None:
        return verdict(item, "case_closed")
    run = run_row(session, client, task, READ, "done", body, item, at)
    _store(request, answer)
    set_fields(request, note=LATE_AR, reply_run_id=run.id)
    timeline(session, task, f"{LATE_AR}: " + ("إغلاق الفرع" if answer[0] else "لا إغلاق"),
             "info", {"run_id": run.id}, at)
    audit.record(session, client.tenant_id, actor(client), "masar.reply_late",
                 "masar_request", request.id,
                 after={"request_no": request.request_no, "closure": answer[0]})
    if answer[0]:
        alert(session, request.case, f"{LATE_AR}: طلب مسار {request.request_no} أفاد بإغلاق الفرع")
    return verdict(item, "case_closed")
