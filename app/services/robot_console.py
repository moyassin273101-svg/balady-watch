"""The robot PC's console (docs/rpa/OPERATOR_CONSOLE.md, MVP for one device).

Over the existing robot runs: the run button makes a run `ready`; a console listening for its
tenant's ready runs reserves one (atomic: one console, once), gets the run's launch block
(its own callback token only) and starts the UiPath process, which reports through the
existing /rpa/runs/{id}/steps|files|result callbacks. The first callback starts the run.

- One owner per ready run, first come: a console's reserve() or the operator's launch from
  the browser; the other is refused (409). The run button gives such a run no tokens.
- Allowed processes come from config (RPA_CONSOLE_PROCESSES), never from a request.
- A reservation not started within RPA_CONSOLE_START_SECONDS (120) is released (the run is
  `ready` again, its tokens void) with an alert; a console silent for 3 heartbeats is
  `offline` with an alert. Both are applied by sweep(), which robots.sweep() calls.
- Every reserve, release and start failure is audited (`robot_run.reserve` / `.release`).
- The heartbeat's answer tells the console to stop a run it holds that ended without the
  robot's success (cancelled, failed, expired): `stop_run`.
"""
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import LOCK_STATUSES, Alert, RobotConsole, RobotDefinition, RobotRun
from app.services import audit
from app.services.access import Principal
from app.services.masar_work import set_fields
from app.services.robot_errors import RobotError, ended_reason
from app.timeutil import utc_now

log = logging.getLogger(__name__)
NOT_FOUND_AR = "هذا التشغيل غير موجود"
NOT_ALLOWED_AR = "هذه العملية غير مسموح بها لجهاز الروبوت"
TAKEN_AR = "هذا التشغيل محجوز بالفعل أو غير جاهز للبدء"
START_LOST_AR = "حجز جهاز الروبوت التشغيل رقم {run} ولم يبدأ خلال {secs} ثانية؛ أُعيد التشغيل جاهزًا"
# A run its console must stop: it ended, and not by the robot's own success.
STOP_STATUSES: tuple[str, ...] = ("cancelled", "failed", "expired")
OFFLINE_AR = "توقف جهاز الروبوت عن إرسال الإشارة منذ {at}؛ تحقّق من تشغيله ومن الشبكة"


@dataclass(frozen=True)
class ConsoleSettings:
    processes: tuple[str, ...]
    heartbeat_seconds: int
    start_seconds: int


def _num(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name) or default)
    except ValueError:
        return default
    return value if low <= value <= high else default


def settings() -> ConsoleSettings:
    raw = os.getenv("RPA_CONSOLE_PROCESSES") or ""
    return ConsoleSettings(
        processes=tuple(p.strip() for p in raw.split(",") if p.strip()),
        heartbeat_seconds=_num("RPA_CONSOLE_HEARTBEAT_SECONDS", 30, 5, 300),
        start_seconds=_num("RPA_CONSOLE_START_SECONDS", 120, 30, 1800))


@dataclass(frozen=True)
class Beat:
    """A heartbeat's answer: the console, and whether it must stop the run it reported."""
    console: RobotConsole
    stop_run: bool = False
    ended_reason: str | None = None     # why the reported run is over; None while it is live


def owns(run: RobotRun) -> bool:
    """A run a console holds (reserved): its start timeout applies, not the tab's heartbeat."""
    return run.console_id is not None


def first_block(session: Session, run: RobotRun, at: datetime) -> dict[str, Any] | None:
    """The run button's launch block. None for a run a console may start: it waits, ready
    and without tokens, for its one owner, the first to take it (a console's reserve() or
    the operator's launch from the browser)."""
    from app.services import robots  # robots.sweep() imports this module
    if run.provider == "uipath" and run.definition.uipath_process_name in settings().processes:
        return None
    return robots._launch(session, run, at)


def claim_launch(session: Session, run: RobotRun, at: datetime) -> bool:
    """The operator's browser takes a ready run nobody launched yet (no console, no other
    tab). One conditional UPDATE, as in reserve(): of two launches, or of a launch and a
    reservation at the same time, one wins; a launched run is never launched again."""
    won = session.execute(  # type: ignore[attr-defined]
        update(RobotRun).where(RobotRun.tenant_id == run.tenant_id, RobotRun.id == run.id,
                               RobotRun.status == "ready", RobotRun.console_id.is_(None),
                               RobotRun.launched_at.is_(None))
        .values(launched_at=at).execution_options(synchronize_session=False)).rowcount
    if won == 1:
        session.refresh(run)
    return bool(won == 1)


def console_of(session: Session, principal: Principal, at: datetime | None = None) -> RobotConsole:
    """The caller's console row, made on its first call."""
    row = session.scalars(select(RobotConsole).where(
        RobotConsole.tenant_id == principal.tenant_id,
        RobotConsole.user_id == principal.user_id)).first()
    if row is None:
        try:
            with session.begin_nested():        # two first calls at once: one inserts
                made = at or utc_now()          # seen now: a silent device is then found
                row = RobotConsole(tenant_id=principal.tenant_id, user_id=principal.user_id,
                                   state="idle", created_at=made, last_seen_at=made)
                session.add(row)
                session.flush()
        except IntegrityError:
            row = session.scalars(select(RobotConsole).where(
                RobotConsole.tenant_id == principal.tenant_id,
                RobotConsole.user_id == principal.user_id)).one()
    return row


def ready_runs(session: Session, tid: str) -> list[dict[str, Any]]:
    """The tenant's ready runs of an allowed process that nobody took (no console's
    reservation, no launch from a browser), oldest first.
    `generation` (how many times it was reserved) is for the stream's dedup only."""
    allowed = settings().processes
    if not allowed:
        return []
    rows: Any = session.execute(
        select(RobotRun.id, RobotRun.action, RobotRun.reservations).join(
            RobotDefinition, RobotDefinition.id == RobotRun.robot_definition_id)
        .where(RobotRun.tenant_id == tid, RobotRun.status == "ready",
               RobotRun.console_id.is_(None), RobotRun.launched_at.is_(None),
               RobotDefinition.uipath_process_name.in_(allowed))
        .order_by(RobotRun.id)).all()
    return [{"run_id": r.id, "action": r.action, "generation": r.reservations} for r in rows]


def reserve(session: Session, principal: Principal, run_id: int,
            now: datetime | None = None) -> tuple[RobotRun, dict[str, Any]]:
    """Reserve a ready run for the caller's console and return its launch block. One
    conditional UPDATE decides between two consoles. Commits."""
    from app.services import robots  # robots.sweep() imports this module
    at = now or utc_now()
    robots.sweep(session, principal.tenant_id, at)
    console = console_of(session, principal, at)
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == principal.tenant_id, RobotRun.id == run_id)).first()
    if run is None:
        raise RobotError(NOT_FOUND_AR, 404)
    if run.definition.uipath_process_name not in settings().processes:
        _audit(session, run, principal, "reserve", "denied", "NOT_ALLOWED")
        session.commit()
        raise RobotError(NOT_ALLOWED_AR, 403, run_id)
    won = session.execute(  # type: ignore[attr-defined]
        update(RobotRun).where(RobotRun.tenant_id == principal.tenant_id,
                               RobotRun.id == run_id, RobotRun.status == "ready",
                               RobotRun.console_id.is_(None), RobotRun.launched_at.is_(None))
        .values(console_id=console.id, reserved_at=at,
                reservations=RobotRun.reservations + 1)
        .execution_options(synchronize_session=False)).rowcount
    if won != 1:
        session.rollback()
        raise RobotError(TAKEN_AR, 409, run_id)
    session.refresh(run)
    body = robots._launch(session, run, at)         # new tokens: this run's own, once
    set_fields(console, state="busy", last_seen_at=at)
    _audit(session, run, principal, "reserve", "success")
    session.commit()
    return run, body


def heartbeat(session: Session, principal: Principal, run_id: int | None,
              now: datetime | None = None) -> Beat:
    """The console is alive (busy with run_id, or idle). `stop_run` for the reported run
    only, which is this console's own in its tenant (any other is 404): true once that run
    was cancelled, failed or expired, so the device stops its process. Commits."""
    from app.services import robots
    at = now or utc_now()
    robots.sweep(session, principal.tenant_id, at)
    console = console_of(session, principal, at)
    stop, reason = False, None
    if run_id is not None:
        run = session.scalars(select(RobotRun).where(
            RobotRun.tenant_id == principal.tenant_id, RobotRun.id == run_id,
            RobotRun.console_id == console.id)).first()
        if run is None:
            raise RobotError(NOT_FOUND_AR, 404)
        stop, reason = run.status in STOP_STATUSES, ended_reason(run.status)
        if run.status in LOCK_STATUSES:         # a finished run's beat is not moved
            set_fields(run, last_heartbeat_at=at)
    set_fields(console, state="busy" if run_id is not None else "idle", last_seen_at=at)
    session.commit()
    return Beat(console, stop, reason)


def sweep(session: Session, tid: str, at: datetime) -> None:
    """Release reservations not started in time; mark silent consoles offline. Both raise
    an alert once (DB unique topic). No commit (the caller's sweep commits)."""
    s = settings()
    for run in session.scalars(select(RobotRun).where(
            RobotRun.tenant_id == tid, RobotRun.status == "ready",
            RobotRun.console_id.is_not(None),
            RobotRun.reserved_at <= at - timedelta(seconds=s.start_seconds))).all():  # type: ignore[arg-type]
        released = _release(session, run.id, run.console_id, run.reserved_at)
        session.expire(run)
        if not released:
            continue                        # released or reserved again meanwhile
        _alert(session, tid, f"start:{run.id}:{run.reservations}",
               START_LOST_AR.format(run=run.id, secs=s.start_seconds), at)
        _audit(session, run, None, "release", "failed", "START_LOST")
        log.warning("robot run %s: console reservation not started, released", run.id)
    silent = at - timedelta(seconds=3 * s.heartbeat_seconds)
    for console in session.scalars(select(RobotConsole).where(
            RobotConsole.tenant_id == tid, RobotConsole.state != "offline",
            RobotConsole.last_seen_at <= silent)).all():  # type: ignore[arg-type]
        seen = console.last_seen_at.isoformat(timespec="seconds")
        went = session.execute(          # only while still silent: a late heartbeat wins
            update(RobotConsole).where(
                RobotConsole.id == console.id, RobotConsole.state != "offline",
                RobotConsole.last_seen_at <= silent)  # type: ignore[arg-type]
            .values(state="offline").execution_options(synchronize_session=False))
        if went.rowcount == 1:  # type: ignore[attr-defined]
            _alert(session, tid, f"offline:{console.id}:{seen}", OFFLINE_AR.format(at=seen), at)


def _release(session: Session, run_id: Any, console_id: Any, reserved_at: Any) -> bool:
    """Clear the reservation the sweep read, only if it is still that one (same console and
    time, still ready): a newer reservation is never cleared."""
    done = session.execute(
        update(RobotRun).where(
            RobotRun.id == run_id, RobotRun.status == "ready",
            RobotRun.console_id == console_id, RobotRun.reserved_at == reserved_at)
        .values(console_id=None, reserved_at=None, callback_token_hash=None,
                launch_token_hash=None, launched_at=None, last_heartbeat_at=None)
        .execution_options(synchronize_session=False))
    return done.rowcount == 1  # type: ignore[attr-defined]


def sweep_all(session: Session) -> None:
    """robots.sweep for every tenant (the worker's loop): one tenant's error is logged."""
    from app.models import Tenant
    from app.services import robots
    tids: list[str] = list(session.scalars(select(Tenant.id).order_by(Tenant.id)))
    for tid in tids:
        try:
            robots.sweep(session, tid)
        except Exception as e:
            session.rollback()
            log.error("robot sweep failed for tenant %s: %s", tid, type(e).__name__)


def _alert(session: Session, tid: str, topic: str, message: str, at: datetime) -> None:
    try:
        with session.begin_nested():
            session.add(Alert(tenant_id=tid, kind="robot_console", topic=topic,
                              level="critical", message=message, created_at=at))
    except IntegrityError:
        pass                                    # already raised: the DB says so


def _audit(session: Session, run: RobotRun, principal: Principal | None, event: str,
           outcome: str, code: str | None = None) -> None:
    actor = (audit.Actor(principal.email, principal.user_id) if principal is not None
             else audit.SYSTEM)
    audit.record(session, run.tenant_id, actor, f"robot_run.{event}", "robot_run",
                 entity_id=run.id, after={"action": run.action, "case_id": run.case_id,
                                          "console_id": run.console_id, "code": code},
                 outcome=outcome)
