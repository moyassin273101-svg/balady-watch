"""RPA Bridge use cases (P2.2): portal account people, robot runs with the account lock and
queue, the launching tab's heartbeat, and the robot's step and file callbacks. Robot
definitions (seed, admin edits) are in robot_registry / robot_definitions, the result
callback in robot_results, the read models in robot_views.

Rules (docs/rpa/BALADY_ROBOT_CONTRACT.md §1, docs/API_CONTRACT_P2.md):
- Only the portal account's robot operator (who also holds robots:run on the case's branch)
  starts or launches runs (a launched run is never launched again).
- One ready/running run per account (partial unique index), the rest queue in id order.
- A launched attended run whose tab stops sending heartbeats (or sends the pagehide beacon)
  fails with TAB_CLOSED; a ready run not started in time expires, a running run without
  callbacks fails with LOCK_TIMEOUT. Each of these releases the lock and promotes the next.
- Tokens (robot callback, tab beacon) are random, returned once, stored as SHA-256.
"""
import hashlib
import hmac
import logging
import re
import secrets
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_RUN_STATUSES,
    LOCK_STATUSES,
    OPEN_TASK_STATES,
    STEP_STATUSES,
    Asset,
    Branch,
    Case,
    Document,
    PortalAccount,
    RobotRun,
    RobotRunStep,
    Role,
    Task,
    User,
    UserRole,
    case_ref,
)
from app.services import audit, nafath, robot_console, robot_guards
from app.services.access import Principal
from app.services.events import emit
from app.services.robot_definitions import case_definitions
from app.services.robot_errors import BATCH_STEP_AR, NO_ROBOT_AR, RobotError  # noqa: F401
from app.services.robot_guards import after_finish, awaits_check, next_definition
from app.services.robot_settings import RpaSettings, insecure_urls, rpa_settings  # noqa: F401
from app.services.storage import get_storage
from app.tenancy import current_tenant
from app.timeutil import utc_now
from orchestrator.contract import (
    STEP_BY_SEQ,
    build_input,
    steps_for,
)

log = logging.getLogger("balady_watch.robots")

MAX_SCREENSHOT = 5 * 1024 * 1024
MAX_FILE = 10 * 1024 * 1024
SCREENSHOT_TYPES = {"image/png": "png", "image/jpeg": "jpg"}
# The content must match the claimed type: the screenshot is served back via a URL.
SCREENSHOT_MAGIC = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
FILE_KINDS = ("license_pdf",)
# The actions whose robot uploads files (§5.2): only the download hands back a PDF.
FILE_ACTIONS = ("download_license",)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _matches(token: str | None, stored: str | None) -> bool:
    return bool(token and stored and hmac.compare_digest(_hash(token), stored))


# --- Setup ------------------------------------------------------------------------------


def set_account_people(session: Session, tenant_id: str, key: str, actor: audit.Actor, *,
                       nafath_owner_user_id: int | None,
                       robot_operator_user_id: int | None) -> PortalAccount:
    """Admin setting: the account's Nafath owner and its one robot operator (audited). The
    operator must hold the robot_operator role. Commits."""
    account = account_by_key(session, tenant_id, key)
    for uid in (nafath_owner_user_id, robot_operator_user_id):
        user = session.get(User, uid) if uid is not None else None
        if uid is not None and (user is None or user.tenant_id != tenant_id):
            raise RobotError("هذا المستخدم غير موجود", 422)
    if robot_operator_user_id is not None:
        has_role = session.scalar(
            select(func.count()).select_from(UserRole).join(Role, UserRole.role_id == Role.id)
            .where(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id,
                   UserRole.user_id == robot_operator_user_id, Role.key == "robot_operator"))
        if not has_role:
            raise RobotError("يجب أن يملك المستخدم دور مشغّل الروبوت أولًا", 422)
    before = {"nafath_owner_user_id": account.nafath_owner_user_id,
              "robot_operator_user_id": account.robot_operator_user_id}
    account.nafath_owner_user_id = nafath_owner_user_id
    account.robot_operator_user_id = robot_operator_user_id
    after = {"nafath_owner_user_id": nafath_owner_user_id,
             "robot_operator_user_id": robot_operator_user_id}
    audit.record(session, tenant_id, actor, "portal_account.update", "portal_account",
                 account.key, before=before, after=after)
    session.commit()
    return account


def account_by_key(session: Session, tid: str, key: str) -> PortalAccount:
    account = session.scalars(select(PortalAccount).where(
        PortalAccount.tenant_id == tid, PortalAccount.key == key)).first()
    if account is None:
        raise RobotError("حساب البوابة هذا غير موجود", 404)
    return account


def accounts_by_key(session: Session, tid: str) -> dict[str, PortalAccount]:
    return {a.key: a for a in session.scalars(
        select(PortalAccount).where(PortalAccount.tenant_id == tid))}


# --- The run button ----------------------------------------------------------------------


def may_run(principal: Principal, account: PortalAccount | None, branch_id: int) -> bool:
    return (account is not None and account.robot_operator_user_id == principal.user_id
            and principal.can("robots", "run", branch_id))


# --- Runs: request, launch, cancel, heartbeat, abandon ------------------------------------


def _new_tokens(run: RobotRun) -> tuple[str, str]:
    callback, launch = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    run.callback_token_hash, run.launch_token_hash = _hash(callback), _hash(launch)
    return callback, launch


def launch_body(session: Session, run: RobotRun, callback_token: str,
                launch_token: str) -> dict[str, Any]:
    """The launch block of the API (robot contract §3 input)."""
    s = rpa_settings()
    asset: Asset = run.case.asset
    earlier = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == run.tenant_id, RobotRun.case_id == run.case_id,
        RobotRun.status == "done", RobotRun.action == "submit_renewal")
        .order_by(RobotRun.id.desc())).first()
    request_number = ((earlier.result_json or {}).get("request_number", "")
                      if earlier else run.case.portal_request_no or "")
    inputs = build_input(
        run_id=run.id, case_ref=case_ref(run.case_id), action=run.action,
        branch_code=asset.branch.code, license_number=asset.number or "", cr_number="",
        request_number=request_number, portal_account=run.account.key,
        callback_base_url=s.callback_base_url, callback_token=callback_token)
    return {"provider": run.provider, "mode": run.mode,
            "process_name": run.definition.uipath_process_name,
            "launch_token": launch_token, "heartbeat_seconds": s.heartbeat_seconds,
            "input_arguments": {"in_BW_Input": inputs}}


def acquire(session: Session, run: RobotRun, now: datetime) -> bool:
    """queued → ready if the account is free. The partial unique index decides a race."""
    holder = session.scalar(select(func.count()).select_from(RobotRun).where(
        RobotRun.tenant_id == run.tenant_id,
        RobotRun.portal_account_id == run.portal_account_id,
        RobotRun.status.in_(LOCK_STATUSES), RobotRun.id != run.id))
    if holder:
        return False
    try:
        with session.begin_nested():
            run.status, run.ready_at = "ready", now
            session.flush()
    except IntegrityError:
        run.status, run.ready_at = "queued", None
        return False
    _notify_ready(run)
    return True


def _notify_ready(run: RobotRun) -> None:
    # Email arrives with human tasks (P2.5); until then the notice is logged.
    owner = run.account.nafath_owner_user_id
    log.info("robot run %s ready on %s: notify Nafath owner user %s and operator %s",
             run.id, run.account.key, owner, run.account.robot_operator_user_id)


def _scoped_task(session: Session, principal: Principal, task_id: int) -> Task:
    tid = principal.tenant_id
    q = (select(Task).join(Case, Task.case_id == Case.id)
         .join(Asset, Case.asset_id == Asset.id).join(Branch, Asset.branch_id == Branch.id)
         .where(Task.tenant_id == tid, Case.tenant_id == tid, Asset.tenant_id == tid,
                Branch.tenant_id == tid, Task.id == task_id))
    scope = principal.branch_scope("cases", "read")
    if scope is not None:
        q = q.where(Branch.id.in_(scope))
    task = session.scalars(q).first()
    if task is None:
        raise RobotError("هذه المهمة غير موجودة", 404)
    return task


def request_run(session: Session, principal: Principal, task_id: int,
                now: datetime | None = None) -> tuple[RobotRun, dict[str, Any] | None]:
    """The run button: a run `ready` (with the launch block) or `queued`. Commits."""
    at = now or utc_now()
    tid = principal.tenant_id
    sweep(session, tid, at)
    task = _scoped_task(session, principal, task_id)
    if task.step.type != "robot" or task.state not in OPEN_TASK_STATES:
        raise RobotError("هذه الخطوة ليست خطوة روبوت مفتوحة", 409)
    definition = next_definition(
        session, task, case_definitions(session, task.case))
    if definition is None or definition.mode == "batch":     # batch: the daily robot's
        raise RobotError(NO_ROBOT_AR if definition is None else BATCH_STEP_AR, 409)
    account = accounts_by_key(session, tid).get(definition.account_key)
    if not may_run(principal, account, task.case.asset.branch_id):
        raise RobotError("تشغيل الروبوت متاح فقط لمشغّل الروبوت المعيَّن على الحساب", 403)
    active = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.task_id == task.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first()
    if active is not None:
        raise RobotError("يوجد تشغيل جارٍ بالفعل لهذه المهمة", 409, active.id)
    run = RobotRun(tenant_id=tid, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=definition.id, portal_account_id=account.id,
                   action=definition.action, mode=definition.mode,
                   provider=definition.provider, requested_by=principal.user_id,
                   status="queued", created_at=at)
    session.add(run)
    try:
        session.flush()
    except IntegrityError as e:        # a parallel request for the same task won
        session.rollback()
        raise RobotError("يوجد تشغيل جارٍ بالفعل لهذه المهمة", 409) from e
    body = robot_console.first_block(session, run, at) if acquire(session, run, at) else None
    emit_run(session, run)
    audit_run(session, run, audit.actor_of(principal), "start")
    session.commit()
    return run, body


def emit_run(session: Session, run: RobotRun) -> None:
    """Queue the run's new status for the case's live stream."""
    emit(session, run.tenant_id, run.case_id, "robot_run", {"run_id": run.id})


def audit_run(session: Session, run: RobotRun, actor: audit.Actor, event: str) -> None:
    """audit_log `robot_run.<event>`: start, launch, cancel, result or timeout."""
    bad = run.status in ("failed", "expired")
    audit.record(session, run.tenant_id, actor, f"robot_run.{event}", "robot_run", run.id,
                 after={"case_id": run.case_id, "task_id": run.task_id, "action": run.action,
                        "status": run.status, "error_code": run.error_code},
                 outcome="failed" if bad else "success")


def _launch(session: Session, run: RobotRun, at: datetime) -> dict[str, Any]:
    callback, launch = _new_tokens(run)
    run.launched_at = run.last_heartbeat_at = at
    session.flush()
    return launch_body(session, run, callback, launch)


def _operator_run(session: Session, principal: Principal, run_id: int) -> RobotRun:
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == principal.tenant_id, RobotRun.id == run_id)).first()
    if run is None or not principal.can("cases", "read", run.case.asset.branch_id):
        raise RobotError("هذا التشغيل غير موجود", 404)
    return run


def launch(session: Session, principal: Principal, run_id: int,
           now: datetime | None = None) -> tuple[RobotRun, dict[str, Any]]:
    """The launch block of a `ready` run nobody launched yet; a live one is refused. Commits."""
    at = now or utc_now()
    sweep(session, principal.tenant_id, at)
    run = _operator_run(session, principal, run_id)
    if not may_run(principal, run.account, run.case.asset.branch_id):
        raise RobotError("تشغيل الروبوت متاح فقط لمشغّل الروبوت المعيَّن على الحساب", 403)
    if not robot_console.claim_launch(session, run, at):    # not ready, or already live
        raise robot_guards.launch_refusal(session, run)
    body = _launch(session, run, at)
    audit_run(session, run, audit.actor_of(principal), "launch")
    session.commit()
    return run, body


def cancel(session: Session, principal: Principal, run_id: int,
           now: datetime | None = None) -> RobotRun:
    """Cancel an active run (queued, ready or running); the lock goes to the next. Commits."""
    at = now or utc_now()
    run = _operator_run(session, principal, run_id)
    from app.services.robot_views import may_cancel  # it imports this module
    if not may_cancel(principal, run):
        raise RobotError("غير مسموح لك بإلغاء هذا التشغيل", 403)
    session.refresh(run, with_for_update=True)   # after a callback's write, never over it
    if run.status not in ACTIVE_RUN_STATUSES:
        raise RobotError("انتهى هذا التشغيل بالفعل", 409, run.id)
    finish_run(session, run, "cancelled", None, None, at, audit.actor_of(principal), "cancel")
    session.commit()
    return run


def heartbeat(session: Session, principal: Principal, run_id: int,
              now: datetime | None = None) -> None:
    """The launching tab is still open. A run that is over: 409 with why (`code`). Commits."""
    at = now or utc_now()
    sweep(session, principal.tenant_id, at)
    run = _operator_run(session, principal, run_id)
    if run.account.robot_operator_user_id != principal.user_id:
        raise RobotError("غير مسموح", 403)
    if run.status not in LOCK_STATUSES or run.launched_at is None:
        raise RobotError("هذا التشغيل ليس قيد التنفيذ", 409, run.id, over=run.status)
    run.last_heartbeat_at = at
    session.commit()


def abandon(session: Session, run_id: int, launch_token: str,
            now: datetime | None = None) -> None:
    """The pagehide beacon (no Authorization header: the launch token proves the tab).
    Fails a launched run with TAB_CLOSED; already finished = no-op. Commits."""
    run = _token_run(session, run_id)
    if run is None or not _matches(launch_token, run.launch_token_hash):
        raise RobotError("غير مسموح", 403)
    if run.status in LOCK_STATUSES:
        finish_run(session, run, "failed", "TAB_CLOSED", "أُغلقت صفحة تشغيل الروبوت",
                   now or utc_now(), event="abandon")
        session.commit()


# --- Finishing, the sweep, the queue -------------------------------------------------------


def finish_run(session: Session, run: RobotRun, status: str, error_code: str | None,
               error: str | None, at: datetime, actor: audit.Actor = audit.SYSTEM,
               event: str = "timeout") -> None:
    """The run ends (audited as robot_run.<event>; the sweep's timeouts are the system's)."""
    was_holding = run.status in LOCK_STATUSES
    run.status, run.finished_at = status, at
    run.error_code, run.error = error_code, error
    audit_run(session, run, actor, event)
    # Token hashes stay: a repeated result or beacon is answered idempotently, and nothing
    # else is accepted on a finished run.
    session.flush()
    emit_run(session, run)
    after_finish(session, run, at)         # status check before a submit, failed-run limit
    if status == "done" and awaits_check(run):
        run.task.state = "checking"      # agent_check verifies the robot's work (P2.3)
        emit(session, run.tenant_id, run.case_id, "task", {"task_id": run.task_id})
    if was_holding:
        _promote_next(session, run.tenant_id, run.portal_account_id, at)
    log.info("robot run %s %s %s", run.id, status, error_code or "")


def _promote_next(session: Session, tid: str, account_id: int, at: datetime) -> None:
    nxt = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.portal_account_id == account_id,
        RobotRun.status == "queued")
        .order_by(RobotRun.id)).first()
    if nxt is not None and acquire(session, nxt, at):
        emit_run(session, nxt)


def sweep(session: Session, tenant_id: str | None = None,
          now: datetime | None = None, commit: bool = True) -> int:
    """Time out runs that hold an account: tab closed (no heartbeat), ready not started in
    time, running without callbacks. Returns how many were finished. Commits unless
    commit=False, so a request that is refused right after still keeps the timeouts and
    the promotion of the next queued run.

    Lazy: every robot endpoint, the daily check and the worker's loop call it. Idempotent;
    the outcome is on the run and in audit_log (the system's robot_run.timeout)."""
    tid = current_tenant(tenant_id)
    at = now or utc_now()
    s = rpa_settings()
    done = 0
    robot_console.sweep(session, tid, at)      # console reservations, silent consoles
    for run in session.scalars(select(RobotRun).where(
            RobotRun.tenant_id == tid, RobotRun.status.in_(LOCK_STATUSES))
            .order_by(RobotRun.id)).all():
        tab = (run.provider == "uipath" and run.launched_at is not None
               and not robot_console.owns(run)      # a console's run: robot_console.sweep
               and (run.last_heartbeat_at or run.launched_at) <= at - s.heartbeat_timeout)
        if tab:
            finish_run(session, run, "failed", "TAB_CLOSED",
                       "أُغلقت صفحة تشغيل الروبوت أو توقفت عن إرسال الإشارة", at)
        elif run.status == "ready" and run.ready_at <= at - s.start_timeout:
            finish_run(session, run, "expired", "LOCK_TIMEOUT",
                       "لم يبدأ التشغيل في الوقت المحدد", at)
        elif run.status == "running" and (run.last_callback_at or run.started_at
                                          or at) <= at - s.stale:
            finish_run(session, run, "failed", "LOCK_TIMEOUT",
                       "لم يرسل الروبوت أي تحديث منذ فترة طويلة", at)
        else:
            continue
        done += 1
    if commit:
        session.commit()
    return done


# --- Robot callbacks -----------------------------------------------------------------------


def _token_run(session: Session, run_id: int) -> RobotRun | None:
    """A run for a token caller (robot callback, tab beacon). These requests are
    authenticated by the run's token, not by a user, so no tenant comes with them: the run's
    own row gives it, the row is then read tenant-filtered and locked (the token check and
    the write are one step for a release or a new reservation), and the token must match."""
    tid = session.scalar(select(RobotRun.tenant_id).where(RobotRun.id == run_id))
    if tid is None:
        return None
    return session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.id == run_id).with_for_update()).first()


def callback_run(session: Session, run_id: int, token: str | None,
                 allow_finished: bool = False) -> RobotRun:
    """The run a callback token opens. Finished runs only for the (idempotent) result."""
    run = _token_run(session, run_id)
    if run is None or not _matches(token, run.callback_token_hash):
        raise RobotError("callback token غير صالح", 401)
    if run.status not in LOCK_STATUSES and not allow_finished:
        log.warning("callback on finished robot run %s (%s) refused", run.id, run.status)
        raise RobotError("انتهى هذا التشغيل", 409, run.id)
    return run


def touch_run(session: Session, run: RobotRun, at: datetime) -> None:
    if run.status == "ready":                 # the first callback starts the run
        run.status, run.started_at = "running", at
        emit_run(session, run)
    run.last_callback_at = at


def record_step(session: Session, run: RobotRun, meta: dict[str, Any],
                screenshot: tuple[bytes, str] | None, now: datetime | None = None
                ) -> RobotRunStep:
    """§5.1, idempotent on (run, seq, status). Commits."""
    at = now or utc_now()
    try:
        seq, status = int(meta["seq"]), str(meta["status"])
        name = str(meta.get("name") or STEP_BY_SEQ[seq].name)
    except (KeyError, TypeError, ValueError) as e:
        raise RobotError("بيانات الخطوة ناقصة أو غير صحيحة", 422) from e
    if (status not in STEP_STATUSES or len(name) > 64
            or seq not in {s.seq for s in steps_for(run.action)}):   # this action's steps only
        raise RobotError("بيانات الخطوة ناقصة أو غير صحيحة", 422)
    if screenshot is not None and (screenshot[1] not in SCREENSHOT_TYPES
                                   or not screenshot[0].startswith(SCREENSHOT_MAGIC[screenshot[1]])
                                   or len(screenshot[0]) > MAX_SCREENSHOT):
        raise RobotError("يجب أن تكون صورة الشاشة PNG أو JPEG وأقل من 5 ميجابايت", 422)
    step = session.scalars(select(RobotRunStep).where(
        RobotRunStep.tenant_id == run.tenant_id, RobotRunStep.run_id == run.id,
        RobotRunStep.seq == seq)).first()
    touch_run(session, run, at)
    if step is not None and step.status == status:
        session.commit()
        return step
    if step is None:
        step = RobotRunStep(tenant_id=run.tenant_id, run_id=run.id, seq=seq)
        session.add(step)
    step.name, step.status, step.at = name, status, at
    step.message = (str(meta["message"])[:2000] if meta.get("message") else None)
    step.data = meta.get("data") if isinstance(meta.get("data"), dict) else None
    if screenshot is not None:
        data, content_type = screenshot
        ext = SCREENSHOT_TYPES[content_type]
        key = f"{run.tenant_id}/robot-runs/{run.id}/{seq:03d}-{status}.{ext}"
        get_storage().put(key, data, content_type)
        step.screenshot_key = key
    emit(session, run.tenant_id, run.case_id, "robot_step", {"run_id": run.id, "seq": seq})
    nafath.on_robot_step(session, run, step, at)        # the Nafath owner's task
    session.commit()
    return step


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def record_file(session: Session, run: RobotRun, kind: str, filename: str,
                content_type: str, data: bytes, now: datetime | None = None) -> Document:
    """§5.2: a PDF from the robot becomes a document of the run's case. Commits."""
    if kind not in FILE_KINDS:
        raise RobotError("نوع الملف غير معروف", 422)
    if run.action not in FILE_ACTIONS:
        raise RobotError("هذا التشغيل لا يرفع ملفات", 422)
    if content_type != "application/pdf" or not data.startswith(b"%PDF") or len(data) > MAX_FILE:
        raise RobotError("يجب أن يكون الملف PDF وأقل من 10 ميجابايت", 422)
    at = now or utc_now()
    touch_run(session, run, at)
    safe = _SAFE.sub("_", filename)[-100:] or "file.pdf"
    key = f"{run.tenant_id}/cases/{run.case_id}/documents/{uuid.uuid4().hex}-{safe}"
    get_storage().put(key, data, content_type)
    doc = Document(tenant_id=run.tenant_id, case_id=run.case_id, kind=kind, s3_key=key,
                   filename=safe, content_type=content_type, size=len(data),
                   robot_run_id=run.id, uploaded_at=at)
    session.add(doc)
    session.flush()
    audit.record(session, run.tenant_id, audit.ROBOT, "document.upload", "document", doc.id,
                 after={"case_id": run.case_id, "kind": kind, "filename": safe,
                        "content_type": content_type, "size": len(data), "run_id": run.id})
    session.commit()
    return doc
