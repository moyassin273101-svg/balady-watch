"""Batch robots' results (renewal v4 design §c, §d, §j.1): one verdict per item, each item
in its own transaction, so one bad item never drops the others.

Verdicts: recorded, acknowledged (no_reply), already_recorded (same item, same values),
conflict (a different value for something recorded: the first stays, an alert), case_closed,
unknown (not this tenant's: nothing about another tenant is revealed), invalid (+ Arabic
detail). This module: the shared helpers and `masar_open_request`; replies are in
app/services/masar_replies.py.
"""
import logging
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Alert, Case, MasarRequest, RobotClient, RobotRun, Task
from app.services import audit
from app.services.agent_steps import record_agent_step
from app.services.events import emit
from app.services.handoff import hand_to_human, set_case_state, touch
from app.services.masar_work import MAX_ATTEMPTS, OPEN, WAITING, definitions, set_fields
from app.services.robots import accounts_by_key
from app.timeutil import utc_now

log = logging.getLogger("balady_watch.masar")

TOOL = "masar_batch"
REQUEST_NO = re.compile(r"^[A-Za-z0-9-]{1,64}$")
UNCERTAIN = "BRANCH_MATCH_UNCERTAIN"
MIN_SCORE = 0.9
EXPIRED_AR = "انتهت مدة حجز هذا العنصر أو لا يخص هذا الحجز؛ يُعاد في التشغيل التالي"
BAD_NO_AR = "رقم طلب مسار غير صالح (حروف إنجليزية وأرقام و- حتى 64)"
TAKEN_AR = ("أبلغ روبوت مسار عن رقم الطلب {no} لهذه الحالة وهو مسجّل لحالة أخرى؛ "
            "راجع الطلب في مسار")
UNSURE_AR = ("لا يوجد اسم محفوظ للفرع في مسار ودرجة المطابقة ناقصة أو أقل من 0.9؛ "
             "أبلغ BRANCH_MATCH_UNCERTAIN بدلًا من done")
CONFLICT_AR = ("أبلغ روبوت مسار عن رقم طلب مختلف ({new}) لحالة سُجّل لها الطلب {old}؛ "
               "راجع الطلبين في مسار")


class Invalid(Exception):
    """An item refused with an Arabic detail; nothing stored."""


def verdict(item: dict[str, Any], name: str, detail: str | None = None) -> dict[str, Any]:
    out = {"work_id": item.get("work_id"), "masar_request_no": item.get("masar_request_no"),
           "verdict": name}
    return {**out, "detail": detail} if detail else out


def actor(client: RobotClient) -> audit.Actor:
    return audit.Actor(f"robot_client:{client.key}")


def each(session: Session, items: list[dict[str, Any]],
         one: Callable[[dict[str, Any]], dict[str, Any]]) -> list[dict[str, Any]]:
    """Run `one` per item in its own transaction; an error drops that item only."""
    out = []
    for raw in items:
        try:
            result = one(raw)
            session.commit()            # the verdict is given only once it is stored
            out.append(result)
        except Invalid as e:
            session.rollback()
            out.append(verdict(raw, "invalid", str(e)))
        except Exception:      # one item's bug must not lose the batch; logged with trace
            session.rollback()
            log.exception("batch result item failed")
            out.append(verdict(raw, "invalid", "تعذّر تسجيل هذا العنصر؛ يُعاد في التشغيل التالي"))
    return out


def claimed_task(session: Session, client: RobotClient, work_id: object) -> Task | None:
    """The tenant's task of this work id (None: unknown)."""
    if not isinstance(work_id, int) or isinstance(work_id, bool):
        raise Invalid("work_id مطلوب")
    # Case then task locked (locked_task's order: no deadlock); one claim's results in turn.
    mine = (Task.tenant_id == client.tenant_id, Task.id == work_id)
    session.scalars(select(Case.id).where(Case.id.in_(select(Task.case_id).where(*mine)))
                    .with_for_update()).first()
    return session.scalars(select(Task).where(*mine).with_for_update()
                           .execution_options(populate_existing=True)).first()


def check_claim(task: Task, claim_id: str, at: datetime) -> None:
    if (task.batch_claim_id != claim_id or task.batch_claimed_until is None
            or task.batch_claimed_until <= at):
        raise Invalid(EXPIRED_AR)


def release(task: Task) -> None:
    set_fields(task, batch_claim_id=None, batch_claimed_until=None, batch_request_key=None,
               batch_client_id=None)


def run_row(session: Session, client: RobotClient, task: Task, action: str, status: str,
            body: dict[str, Any], item: dict[str, Any], at: datetime,
            error: tuple[str | None, str | None] = (None, None)) -> RobotRun:
    """A robot_runs row written finished (§c): never ready/running, no tokens."""
    d = definitions(session, str(client.tenant_id), action).get(task.step.key)
    if d is None:
        raise Invalid("لا يوجد روبوت دفعة نشط لهذه الخطوة")
    account = accounts_by_key(session, str(client.tenant_id))[str(d.account_key)]
    run = RobotRun(tenant_id=client.tenant_id, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=d.id, portal_account_id=account.id, action=action,
                   mode="batch", provider="uipath", status=status, created_at=at,
                   started_at=at, finished_at=at, error_code=error[0], error=error[1],
                   robot_version=str(body.get("robot_version") or "")[:64] or None,
                   contract_version=str(body.get("contract_version"))[:16],
                   result_json={"robot_client": client.key, "item": item})
    session.add(run)
    session.flush()
    return run


def timeline(session: Session, task: Task, text: str, decision: str, data: dict[str, Any],
             at: datetime) -> None:
    record_agent_step(session, str(task.tenant_id), cast(int, task.case_id), tool=TOOL,
                      summary_ar=text, decision=decision, confidence=1.0,
                      task_id=cast(int, task.id), output_json=data,
                      at=at, commit=False)


def alert(session: Session, task_or_case: Any, message: str) -> None:
    case = getattr(task_or_case, "case", task_or_case)
    session.add(Alert(tenant_id=case.tenant_id, asset_id=case.asset_id, level="escalate",
                      message=message))


def finish_task(session: Session, task: Task, at: datetime, outcome: str | None = None) -> None:
    set_fields(task, state="done", completed_at=at, outcome=outcome)
    release(task)
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    _emit(session, task)


def _emit(session: Session, task: Task) -> None:
    emit(session, str(task.tenant_id), cast(int, task.case_id), "task", {"task_id": task.id})


# --- masar_open_request ----------------------------------------------------------------


def open_results(session: Session, client: RobotClient, body: dict[str, Any],
                 now: datetime | None = None) -> list[dict[str, Any]]:
    at = now or utc_now()
    return each(session, body["items"],
                lambda i: _open_item(session, client, body, i, at))


def _open_item(session: Session, client: RobotClient, body: dict[str, Any],
               item: dict[str, Any], at: datetime) -> dict[str, Any]:
    _check_score(item)                      # every path: done, failed, a repeat
    task = claimed_task(session, client, item.get("work_id"))
    if task is None:
        _refused(session, client, item, "unknown_work")
        return verdict(item, "unknown")
    status = item.get("status")
    if status == "done":
        return _opened(session, client, body, task, item, at)
    if status != "failed":
        raise Invalid("الحالة done أو failed فقط")
    check_claim(task, body["claim_id"], at)
    if task.state not in WAITING:           # cancelled by a renewal meanwhile: never reopen
        raise Invalid(EXPIRED_AR)
    return _failed(session, client, body, task, item, at)


def _refused(session: Session, client: RobotClient, item: dict[str, Any], why: str) -> None:
    log.warning("masar result refused for robot client %s: %s", client.key, why)
    audit.record(session, client.tenant_id, actor(client), "masar.result_refused",
                 "robot_client", client.id, after={"reason": why}, outcome="denied")


def _opened(session: Session, client: RobotClient, body: dict[str, Any], task: Task,
            item: dict[str, Any], at: datetime) -> dict[str, Any]:
    number = str(item.get("masar_request_no") or "")
    if not REQUEST_NO.match(number):
        raise Invalid(BAD_NO_AR)
    mine = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == task.tenant_id, MasarRequest.case_id == task.case_id)).first()
    if mine is not None:
        if mine.request_no == number:
            return verdict(item, "already_recorded")
        return _conflict(session, client, task, CONFLICT_AR.format(old=mine.request_no,
                                                                   new=number),
                         {"recorded": mine.request_no, "reported": number},
                         "سُجّل لهذه الحالة رقم طلب آخر")(item)
    if task.case.state not in ACTIVE_CASE_STATES:
        return verdict(item, "case_closed")
    check_claim(task, body["claim_id"], at)     # an expired lease learns nothing more
    taken = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == task.tenant_id, MasarRequest.request_no == number)).first()
    if taken is not None:
        return _conflict(session, client, task, TAKEN_AR.format(no=number),
                         {"reported": number, "recorded_case_id": taken.case_id},
                         "رقم طلب مسار هذا مسجّل بالفعل لحالة أخرى")(item)
    name = _branch_name(item)
    _check_match(task, item)
    run = run_row(session, client, task, OPEN, "done", body, item, at)
    session.add(MasarRequest(tenant_id=task.tenant_id, case_id=task.case_id, task_id=task.id,
                             request_no=number, state="opened", opened_at=at,
                             opened_run_id=run.id))
    _store_branch_name(session, client, task, name)
    finish_task(session, task, at)
    timeline(session, task, f"فُتح طلب مسار رقم {number}", "info",
             {"run_id": run.id}, at)
    audit.record(session, task.tenant_id, actor(client), "masar.request_opened", "task",
                 task.id, after={"case_id": task.case_id, "request_no": number,
                                 "run_id": run.id})
    return verdict(item, "recorded")


def _conflict(session: Session, client: RobotClient, task: Task, message: str,
              data: dict[str, Any], detail: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    alert(session, task, message)
    audit.record(session, task.tenant_id, actor(client), "masar.request_conflict", "task",
                 task.id, after=data, outcome="denied")
    return lambda item: verdict(item, "conflict", detail)


def _branch_name(item: dict[str, Any]) -> str | None:
    name = item.get("masar_branch_name")
    if name is None:
        return None
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 200:
        raise Invalid("اسم الفرع في مسار حتى 200 حرف")
    return name.strip()


def _check_score(item: dict[str, Any]) -> None:
    s = item.get("match_score")
    if s is not None and (type(s) not in (int, float) or not 0 <= s <= 1):  # bool is refused
        raise Invalid("match_score بين 0 و1")


def _check_match(task: Task, item: dict[str, Any]) -> None:
    """A branch with no saved Masar name is chosen by the robot: it must be sure (§j.1)."""
    score = item.get("match_score")
    if not task.case.asset.branch.masar_branch_name and (
            not isinstance(score, int | float) or score < MIN_SCORE):
        raise Invalid(UNSURE_AR)


def _store_branch_name(session: Session, client: RobotClient, task: Task,
                       name: str | None) -> None:
    branch = task.case.asset.branch
    if name is None or branch.masar_branch_name:
        return
    branch.masar_branch_name = name
    audit.record(session, task.tenant_id, actor(client), "branch.masar_name", "branch",
                 branch.id, before={"masar_branch_name": None},
                 after={"masar_branch_name": name})


def _candidates(item: dict[str, Any]) -> list[dict[str, Any]]:
    raw = item.get("candidates") or []
    if not isinstance(raw, list) or len(raw) > 5:
        raise Invalid("المرشّحون حتى 5")
    out = []
    for c in raw:
        name, score = (c or {}).get("name"), (c or {}).get("score")
        if (not isinstance(name, str) or not 0 < len(name) <= 200
                or not isinstance(score, int | float) or not 0 <= score < MIN_SCORE):
            raise Invalid("مرشّح غير صالح: اسم حتى 200 حرف ودرجة أقل من 0.9")
        out.append({"name": name, "score": float(score)})
    return out


def _failed(session: Session, client: RobotClient, body: dict[str, Any], task: Task,
            item: dict[str, Any], at: datetime) -> dict[str, Any]:
    code = str(item.get("error_code") or "UNKNOWN")[:32]
    message = str(item.get("error_message") or "")[:500] or None
    candidates = _candidates(item) if code == UNCERTAIN else []
    run = run_row(session, client, task, OPEN, "failed", body,
                  {**item, "candidates": candidates}, at, (code, message))
    attempts = cast(int, task.batch_attempts or 0) + 1
    set_fields(task, batch_attempts=attempts)
    release(task)
    text = f"تعذّر فتح طلب مسار: {code}" + (f" — {message}" if message else "")
    timeline(session, task, text, "info", {"run_id": run.id}, at)
    audit.record(session, task.tenant_id, actor(client), "masar.request_failed", "task",
                 task.id, after={"run_id": run.id, "error_code": code}, outcome="failed")
    if code == UNCERTAIN:
        names = "، ".join(c["name"] for c in candidates) or "لا يوجد"
        hand_to_human(session, task, "لم يتأكد روبوت مسار من اسم الفرع؛ أكّد اسم الفرع في "
                      f"مسار (المرشّحون: {names})", 1.0, at)
        # the escalation's reason, read by the confirm-branch action (masar_branch)
        set_fields(task, check_result={**(task.check_result or {}), "code": UNCERTAIN,
                                       "candidates": candidates})
    elif attempts >= MAX_ATTEMPTS:
        hand_to_human(session, task, f"فشل روبوت مسار {attempts} مرات (آخر سبب: "
                      f"{code})؛ المهمة تحتاج إلى متابعة يدوية", 1.0, at)
    _emit(session, task)
    return verdict(item, "recorded")
