"""RPA Bridge use cases (P2.2): portal accounts and robot definitions, robot runs with the
account lock and queue, the launching tab's heartbeat, robot callbacks, and the reads for
the case page, the queue and the diagnostics page.

Rules (docs/rpa/BALADY_ROBOT_CONTRACT.md §1, docs/API_CONTRACT_P2.md):
- Only the portal account's robot operator (who also holds robots:run on the case's branch)
  starts, launches or re-launches runs.
- One ready/running run per account (partial unique index), the rest queue in id order.
- A launched attended run whose tab stops sending heartbeats (or sends the pagehide beacon)
  fails with TAB_CLOSED; a ready run not started in time expires, a running run without
  callbacks fails with LOCK_TIMEOUT. Each of these releases the lock and promotes the next.
- Tokens (robot callback, tab beacon) are random, returned once, stored as SHA-256.
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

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
    RobotDefinition,
    RobotRun,
    RobotRunStep,
    Role,
    Task,
    User,
    UserRole,
    case_ref,
)
from app.portals.registry import adapters as portal_adapters
from app.services import audit
from app.services.access import Principal
from app.services.audit import Actor
from app.services.events import emit
from app.services.storage import get_storage
from app.tenancy import current_tenant
from orchestrator.contract import (
    ERROR_CODES,
    OUTPUT_KEYS,
    PLATFORM_ERROR_CODES,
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


class RobotError(Exception):
    """A refused robot request: Arabic message for the API detail, HTTP status, and the run
    it is about (e.g. the active run on 409)."""

    def __init__(self, message: str, status: int = 409, run_id: int | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.run_id = message, status, run_id


@dataclass(frozen=True)
class RpaSettings:
    provider_default: str
    mock_scenario: str
    mock_step_seconds: float
    callback_base_url: str
    start_timeout: timedelta
    stale: timedelta
    heartbeat_seconds: int
    heartbeat_timeout: timedelta


def rpa_settings() -> RpaSettings:
    def num(name: str, default: str) -> float:
        return float(os.getenv(name) or default)
    return RpaSettings(
        provider_default=os.getenv("RPA_PROVIDER_DEFAULT") or "mock",
        mock_scenario=os.getenv("RPA_MOCK_SCENARIO") or "ok",
        mock_step_seconds=num("RPA_MOCK_STEP_SECONDS", "0"),
        callback_base_url=(os.getenv("RPA_CALLBACK_BASE_URL") or "http://127.0.0.1:8000"
                           ).rstrip("/"),
        start_timeout=timedelta(minutes=num("RPA_START_TIMEOUT_MINUTES", "10")),
        stale=timedelta(minutes=num("RPA_STALE_MINUTES", "30")),
        heartbeat_seconds=int(num("RPA_HEARTBEAT_SECONDS", "15")),
        heartbeat_timeout=timedelta(seconds=num("RPA_HEARTBEAT_TIMEOUT_SECONDS", "60")),
    )


def insecure_urls(urls: list[str]) -> list[str]:
    """URLs that are not HTTPS (APP_ENV=production refuses them; DESIGN: HTTPS only)."""
    return [u for u in urls if u and urlparse(u).scheme != "https"]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _matches(token: str | None, stored: str | None) -> bool:
    return bool(token and stored and hmac.compare_digest(_hash(token), stored))


# --- Setup ------------------------------------------------------------------------------


def ensure_robot_setup(session: Session, tenant_id: str | None = None) -> list[PortalAccount]:
    """Each Portal Adapter's account and robot definitions, kept in step with the adapter
    (names, process, action, step, account). Admin settings stay: the account's people and
    a definition's provider, mode and is_active. Flushes."""
    tid = current_tenant(tenant_id)
    accounts = accounts_by_key(session, tid)
    existing = {d.key: d for d in session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid))}
    provider = rpa_settings().provider_default
    out = []
    for adapter in portal_adapters():
        spec = adapter.account
        account = accounts.get(spec.key)
        if account is None:
            account = PortalAccount(tenant_id=tid, key=spec.key, portal=adapter.key)
            session.add(account)
        # Adapter-owned fields follow the code; the people (operator, Nafath owner) are admin
        # settings and never change here.
        account.display_name_ar, account.credential_asset = spec.name_ar, spec.credential_asset
        out.append(account)
        for r in adapter.robots:
            d = existing.get(r.key)
            if d is None:
                d = RobotDefinition(tenant_id=tid, key=r.key, mode="attended", is_active=True,
                                    provider=provider if provider in ("mock", "uipath")
                                    else "mock")
                session.add(d)
            # From the adapter, every time. provider / mode / is_active are left as set.
            d.display_name_ar, d.uipath_process_name = r.name_ar, r.process_name
            d.action, d.step_key, d.account_key = r.action, r.step_key, spec.key
    # A robot no adapter declares any more cannot be run (its rows and runs stay).
    declared = {r.key for a in portal_adapters() for r in a.robots}
    for key, d in existing.items():
        if key not in declared:
            d.is_active = False
    session.flush()
    return out


def set_account_people(session: Session, tenant_id: str, key: str, actor: Actor, *,
                       nafath_owner_user_id: int | None,
                       robot_operator_user_id: int | None) -> PortalAccount:
    """Admin setting: the account's Nafath owner and its one robot operator (audited). The
    operator must hold the robot_operator role. Commits."""
    account = account_by_key(session, tenant_id, key)
    for uid in (nafath_owner_user_id, robot_operator_user_id):
        user = session.get(User, uid) if uid is not None else None
        if uid is not None and (user is None or user.tenant_id != tenant_id):
            raise RobotError("المستخدم ده مش موجود", 422)
    if robot_operator_user_id is not None:
        has_role = session.scalar(
            select(func.count()).select_from(UserRole).join(Role, UserRole.role_id == Role.id)
            .where(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id,
                   UserRole.user_id == robot_operator_user_id, Role.key == "robot_operator"))
        if not has_role:
            raise RobotError("لازم المستخدم يكون عنده دور مشغّل الروبوت الأول", 422)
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
        raise RobotError("حساب البوابة ده مش موجود", 404)
    return account


def definitions_by_step(session: Session, tid: str,
                         template_kind: str) -> dict[str, RobotDefinition]:
    """{step key: active robot definition} for one template: its Portal Adapter's robots
    (two portals may both have a "submit_renewal" step)."""
    adapter = next((a for a in portal_adapters() if a.template.kind == template_kind), None)
    keys = [r.key for r in adapter.robots] if adapter else []
    if not keys:
        return {}
    return {d.step_key: d for d in session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid, RobotDefinition.is_active.is_(True),
        RobotDefinition.key.in_(keys)))}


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
                      if earlier else "")
    inputs = build_input(
        run_id=run.id, case_ref=case_ref(run.case_id), action=run.action,
        branch_code=asset.branch.code, license_number=asset.number or "", cr_number="",
        request_number=request_number, portal_account=run.account.key,
        callback_base_url=s.callback_base_url, callback_token=callback_token)
    return {"provider": run.provider, "mode": run.mode,
            "process_name": run.definition.uipath_process_name,
            "launch_token": launch_token, "heartbeat_seconds": s.heartbeat_seconds,
            "input_arguments": {"in_BW_Input": inputs}}


def _acquire(session: Session, run: RobotRun, now: datetime) -> bool:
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
        raise RobotError("المهمة دي مش موجودة", 404)
    return task


def request_run(session: Session, principal: Principal, task_id: int,
                now: datetime | None = None) -> tuple[RobotRun, dict[str, Any] | None]:
    """The run button: a run `ready` (with the launch block) or `queued`. Commits."""
    at = now or datetime.utcnow()
    tid = principal.tenant_id
    sweep(session, tid, at)
    task = _scoped_task(session, principal, task_id)
    if task.step.type != "robot" or task.state not in OPEN_TASK_STATES:
        raise RobotError("الخطوة دي مش خطوة روبوت مفتوحة", 409)
    definition = definitions_by_step(session, tid, task.case.template.kind).get(task.step.key)
    if definition is None:
        raise RobotError("مفيش روبوت متعرّف للخطوة دي", 409)
    account = accounts_by_key(session, tid).get(definition.account_key)
    if not may_run(principal, account, task.case.asset.branch_id):
        raise RobotError("تشغيل الروبوت لمشغّل الروبوت المعيّن على الحساب بس", 403)
    active = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.task_id == task.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first()
    if active is not None:
        raise RobotError("فيه تشغيلة شغالة بالفعل للمهمة دي", 409, active.id)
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
        raise RobotError("فيه تشغيلة شغالة بالفعل للمهمة دي", 409) from e
    body = _launch(session, run, at) if _acquire(session, run, at) else None
    _emit_run(session, run)
    session.commit()
    return run, body


def _emit_run(session: Session, run: RobotRun) -> None:
    """Queue the run's new status for the case's live stream."""
    emit(session, run.tenant_id, run.case_id, "robot_run", {"run_id": run.id})


def _launch(session: Session, run: RobotRun, at: datetime) -> dict[str, Any]:
    callback, launch = _new_tokens(run)
    run.launched_at = run.last_heartbeat_at = at
    session.flush()
    return launch_body(session, run, callback, launch)


def _operator_run(session: Session, principal: Principal, run_id: int) -> RobotRun:
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == principal.tenant_id, RobotRun.id == run_id)).first()
    if run is None or not principal.can("cases", "read", run.case.asset.branch_id):
        raise RobotError("التشغيلة دي مش موجودة", 404)
    return run


def launch(session: Session, principal: Principal, run_id: int,
           now: datetime | None = None) -> tuple[RobotRun, dict[str, Any]]:
    """Re-issue the launch block of a `ready` run (new tokens; the old ones stop). Commits."""
    at = now or datetime.utcnow()
    sweep(session, principal.tenant_id, at)
    run = _operator_run(session, principal, run_id)
    if not may_run(principal, run.account, run.case.asset.branch_id):
        raise RobotError("تشغيل الروبوت لمشغّل الروبوت المعيّن على الحساب بس", 403)
    if run.status != "ready":
        raise RobotError("التشغيلة دي مش جاهزة للتشغيل", 409, run.id)
    body = _launch(session, run, at)
    session.commit()
    return run, body


def cancel(session: Session, principal: Principal, run_id: int,
           now: datetime | None = None) -> RobotRun:
    """Operator or manager cancels a queued/ready run; the lock goes to the next. Commits."""
    at = now or datetime.utcnow()
    run = _operator_run(session, principal, run_id)
    branch_id = run.case.asset.branch_id
    if not (principal.can("robots", "cancel_any", branch_id)
            or may_run(principal, run.account, branch_id)):
        raise RobotError("مش مسموح لك تلغي التشغيلة دي", 403)
    if run.status == "running":
        raise RobotError("الروبوت شغال بالفعل ومينفعش يتلغي من هنا", 409, run.id)
    if run.status not in ("queued", "ready"):
        raise RobotError("التشغيلة دي خلصت بالفعل", 409, run.id)
    _finish(session, run, "cancelled", None, None, at)
    session.commit()
    return run


def heartbeat(session: Session, principal: Principal, run_id: int,
              now: datetime | None = None) -> None:
    """The launching tab is still open. Commits."""
    at = now or datetime.utcnow()
    sweep(session, principal.tenant_id, at)
    run = _operator_run(session, principal, run_id)
    if run.account.robot_operator_user_id != principal.user_id:
        raise RobotError("مش مسموح", 403)
    if run.status not in LOCK_STATUSES or run.launched_at is None:
        raise RobotError("التشغيلة دي مش شغالة", 409, run.id)
    run.last_heartbeat_at = at
    session.commit()


def abandon(session: Session, run_id: int, launch_token: str,
            now: datetime | None = None) -> None:
    """The pagehide beacon (no Authorization header: the launch token proves the tab).
    Fails a launched run with TAB_CLOSED; already finished = no-op. Commits."""
    run = _token_run(session, run_id)
    if run is None or not _matches(launch_token, run.launch_token_hash):
        raise RobotError("مش مسموح", 403)
    if run.status in LOCK_STATUSES:
        _finish(session, run, "failed", "TAB_CLOSED", "اتقفلت صفحة تشغيل الروبوت", now
                or datetime.utcnow())
        session.commit()


# --- Finishing, the sweep, the queue -------------------------------------------------------


def _finish(session: Session, run: RobotRun, status: str, error_code: str | None,
            error: str | None, at: datetime) -> None:
    was_holding = run.status in LOCK_STATUSES
    run.status, run.finished_at = status, at
    run.error_code, run.error = error_code, error
    # Token hashes stay: a repeated result or beacon is answered idempotently, and nothing
    # else is accepted on a finished run.
    session.flush()
    _emit_run(session, run)
    if status == "done" and run.task.state in OPEN_TASK_STATES:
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
    if nxt is not None and _acquire(session, nxt, at):
        _emit_run(session, nxt)


def sweep(session: Session, tenant_id: str | None = None,
          now: datetime | None = None, commit: bool = True) -> int:
    """Time out runs that hold an account: tab closed (no heartbeat), ready not started in
    time, running without callbacks. Returns how many were finished. Commits unless
    commit=False, so a request that is refused right after still keeps the timeouts and
    the promotion of the next queued run.

    Lazy on purpose until the Temporal timer (P2.4): every robot endpoint, GETs included,
    and the daily check call it. It only applies deadlines that are already set, gives the
    same result whoever calls it, and records the outcome on the run itself (status,
    error_code, error, finished_at), so it is not an audited user action."""
    tid = current_tenant(tenant_id)
    at = now or datetime.utcnow()
    s = rpa_settings()
    done = 0
    for run in session.scalars(select(RobotRun).where(
            RobotRun.tenant_id == tid, RobotRun.status.in_(LOCK_STATUSES))
            .order_by(RobotRun.id)).all():
        tab = (run.provider == "uipath" and run.launched_at is not None
               and (run.last_heartbeat_at or run.launched_at) <= at - s.heartbeat_timeout)
        if tab:
            _finish(session, run, "failed", "TAB_CLOSED",
                    "صفحة تشغيل الروبوت اتقفلت أو وقفت تبعت إشارة", at)
        elif run.status == "ready" and run.ready_at <= at - s.start_timeout:
            _finish(session, run, "expired", "LOCK_TIMEOUT",
                    "التشغيلة ماابتدتش في الوقت المحدد", at)
        elif run.status == "running" and (run.last_callback_at or run.started_at
                                          or at) <= at - s.stale:
            _finish(session, run, "failed", "LOCK_TIMEOUT",
                    "الروبوت مابعتش أي تحديث من فترة طويلة", at)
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
    own row gives it, the row is then read tenant-filtered, and the caller must still match
    the token hash before using it."""
    tid = session.scalar(select(RobotRun.tenant_id).where(RobotRun.id == run_id))
    if tid is None:
        return None
    return session.scalars(select(RobotRun).where(RobotRun.tenant_id == tid,
                                                  RobotRun.id == run_id)).first()


def callback_run(session: Session, run_id: int, token: str | None,
                 allow_finished: bool = False) -> RobotRun:
    """The run a callback token opens. Finished runs only for the (idempotent) result."""
    run = _token_run(session, run_id)
    if run is None or not _matches(token, run.callback_token_hash):
        raise RobotError("callback token غير صالح", 401)
    if run.status not in LOCK_STATUSES and not allow_finished:
        log.warning("callback on finished robot run %s (%s) refused", run.id, run.status)
        raise RobotError("التشغيلة دي خلصت", 409, run.id)
    return run


def _touch(session: Session, run: RobotRun, at: datetime) -> None:
    if run.status == "ready":                 # the first callback starts the run
        run.status, run.started_at = "running", at
        _emit_run(session, run)
    run.last_callback_at = at


def record_step(session: Session, run: RobotRun, meta: dict[str, Any],
                screenshot: tuple[bytes, str] | None, now: datetime | None = None
                ) -> RobotRunStep:
    """§5.1, idempotent on (run, seq, status). Commits."""
    at = now or datetime.utcnow()
    try:
        seq, status = int(meta["seq"]), str(meta["status"])
        name = str(meta.get("name") or STEP_BY_SEQ[seq].name)
    except (KeyError, TypeError, ValueError) as e:
        raise RobotError("بيانات الخطوة ناقصة أو غلط", 422) from e
    if (status not in STEP_STATUSES or len(name) > 64
            or seq not in {s.seq for s in steps_for(run.action)}):   # this action's steps only
        raise RobotError("بيانات الخطوة ناقصة أو غلط", 422)
    if screenshot is not None and (screenshot[1] not in SCREENSHOT_TYPES
                                   or not screenshot[0].startswith(SCREENSHOT_MAGIC[screenshot[1]])
                                   or len(screenshot[0]) > MAX_SCREENSHOT):
        raise RobotError("صورة الشاشة لازم تكون PNG أو JPEG وأقل من 5 ميجا", 422)
    step = session.scalars(select(RobotRunStep).where(
        RobotRunStep.tenant_id == run.tenant_id, RobotRunStep.run_id == run.id,
        RobotRunStep.seq == seq)).first()
    _touch(session, run, at)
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
    if name == "login_nafath_requested" and status == "running":
        # The Nafath human task for the account's owner lands with human tasks (P2.5).
        log.info("robot run %s waits for Nafath (owner user %s)", run.id,
                 run.account.nafath_owner_user_id)
    session.commit()
    return step


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def record_file(session: Session, run: RobotRun, kind: str, filename: str,
                content_type: str, data: bytes, now: datetime | None = None) -> Document:
    """§5.2: a PDF from the robot becomes a document of the run's case. Commits."""
    if kind not in FILE_KINDS:
        raise RobotError("نوع الملف مش معروف", 422)
    if run.action not in FILE_ACTIONS:
        raise RobotError("التشغيلة دي مش بترفع ملفات", 422)
    if content_type != "application/pdf" or not data.startswith(b"%PDF") or len(data) > MAX_FILE:
        raise RobotError("الملف لازم يكون PDF وأقل من 10 ميجا", 422)
    at = now or datetime.utcnow()
    _touch(session, run, at)
    safe = _SAFE.sub("_", filename)[-100:] or "file.pdf"
    key = f"{run.tenant_id}/cases/{run.case_id}/documents/{uuid.uuid4().hex}-{safe}"
    get_storage().put(key, data, content_type)
    doc = Document(tenant_id=run.tenant_id, case_id=run.case_id, kind=kind, s3_key=key,
                   filename=safe, content_type=content_type, size=len(data),
                   robot_run_id=run.id, uploaded_at=at)
    session.add(doc)
    session.commit()
    return doc


def record_result(session: Session, run: RobotRun, body: dict[str, Any],
                  now: datetime | None = None) -> RobotRun:
    """§5.3: idempotent; a different second result is 409. Commits."""
    at = now or datetime.utcnow()
    status = body.get("status")
    output = body.get("output") or {}
    code = body.get("error_code") or None
    if status not in ("done", "failed") or not isinstance(output, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in output.items()):
        raise RobotError("نتيجة الروبوت ناقصة أو غلط", 422)
    if status == "failed" and (code not in ERROR_CODES or code in PLATFORM_ERROR_CODES):
        raise RobotError("كود الخطأ مش معروف", 422)
    if run.status not in LOCK_STATUSES:
        same = (run.status == status and (run.result_json or {}) == output
                and run.error_code == code)
        if same:
            return run
        log.warning("robot run %s: result %s after %s refused", run.id, status, run.status)
        raise RobotError("التشغيلة دي خلصت بنتيجة تانية", 409, run.id)
    missing = [k for k in OUTPUT_KEYS[run.action] if k not in output] if status == "done" else []
    _touch(session, run, at)
    run.result_json = output
    message = (str(body.get("error_message"))[:2000] if body.get("error_message") else None)
    if missing:          # a "done" without the contract's keys cannot be checked: fail it
        log.warning("robot run %s: output without %s", run.id, ", ".join(missing))
        status, code = "failed", "SYSTEM_ERROR"
        message = "نتيجة الروبوت ناقصة: " + "، ".join(missing)
    _finish(session, run, status, code if status == "failed" else None, message, at)
    session.commit()
    return run


# --- The mock robot --------------------------------------------------------------------------


class _ServiceCallbacks:
    """orchestrator.mock.Callbacks over the same checks as the HTTP callbacks."""

    def __init__(self, session: Session, run_id: int, token: str) -> None:
        self.session, self.run_id, self.token = session, run_id, token

    def _run(self, allow_finished: bool = False) -> RobotRun:
        return callback_run(self.session, self.run_id, self.token, allow_finished)

    def step(self, meta: dict[str, Any], screenshot: tuple[bytes, str] | None) -> None:
        record_step(self.session, self._run(), meta, screenshot)

    def file(self, kind: str, filename: str, content_type: str, data: bytes) -> int:
        return record_file(self.session, self._run(), kind, filename, content_type, data).id

    def result(self, body: dict[str, Any]) -> None:
        record_result(self.session, self._run(allow_finished=True), body)


def run_mock(session: Session, run_id: int, launch: dict[str, Any]) -> None:
    """Run the mock robot for a `ready` mock run (server-side, after the response)."""
    import json

    from orchestrator.mock import MockRobot
    s = rpa_settings()
    inputs = json.loads(launch["input_arguments"]["in_BW_Input"])
    run = _token_run(session, run_id)
    try:
        MockRobot(s.mock_scenario, s.mock_step_seconds).run(
            run.action, inputs, _ServiceCallbacks(session, run_id, inputs["callback_token"]))
    except RobotError as e:            # e.g. the run was cancelled meanwhile
        session.rollback()
        log.warning("mock robot run %s stopped: %s", run_id, e.message)
