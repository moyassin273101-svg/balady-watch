"""The scheduled daily job: the daily check (`run_daily`) and the intake cleanup for every
tenant, once a day from the worker (workflows/daily.py, a Temporal schedule).

- One tenant's failure never stops the others: each tenant runs in its own transactions and
  its result (success, or the error's class) is kept in `job_runs`.
- Running it twice in a day adds nothing: `run_daily` dedupes alerts per license, level and
  day, and opens one case per asset and situation; the cleanup marks what it did.
- When a tenant's last success is older than STALE_HOURS (26) an alert of kind `daily_job`
  is raised, once per tenant and day (a partial unique index).
"""
import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Alert, JobRun, Tenant
from app.services import intake_cleanup
from app.services.checks import run_daily
from app.services.masar_work import set_fields
from app.timeutil import riyadh_today, utc_now

log = logging.getLogger(__name__)
JOB = "daily"
STALE_HOURS = 26
STALE_AR = ("لم تنجح المهمة اليومية (فحص التراخيص وتنظيف الرفع) منذ أكثر من {hours} ساعة؛ "
            "تحقّق من تشغيل محرّك الحالات (worker)")


class CleanupIncomplete(Exception):
    """The cleanup could not delete some expired drafts (storage refused): the run is a
    failure for monitoring; what was deleted stays deleted and the next run retries."""


def _row(session: Session, tid: str) -> JobRun:
    row = session.scalars(select(JobRun).where(JobRun.tenant_id == tid,
                                               JobRun.job == JOB)).first()
    if row is None:
        row = JobRun(tenant_id=tid, job=JOB)
        session.add(row)
    return row


def run_tenant(session: Session, tid: str, today: date, at: datetime) -> None:
    """One tenant: the daily check, then the cleanup. Raises on failure (caller records)."""
    run_daily(session, today=today, tenant_id=tid)
    counts = intake_cleanup.cleanup_tenant(session, tid, at, intake_cleanup.cleanup_days())
    if counts["draft_files_failed"]:
        raise CleanupIncomplete()


def run_all(factory: Callable[[], Session], today: date | None = None,
            now: datetime | None = None) -> dict[str, Any]:
    """Every tenant, each in its own session; returns the tenants that succeeded and failed."""
    day, at = today or riyadh_today(), now or utc_now()
    with factory() as session:
        tenants: list[str] = list(session.scalars(select(Tenant.id).order_by(Tenant.id)))
    done: list[str] = []
    failed: list[str] = []
    for tid in tenants:
        with factory() as session:
            try:
                run_tenant(session, tid, day, at)
                ok, error = True, None
            except Exception as e:      # one tenant must not stop the others
                session.rollback()
                log.error("daily job failed for tenant %s: %s", tid, type(e).__name__)
                ok, error = False, type(e).__name__
            (done if ok else failed).append(tid)
            _record(session, tid, at, error)
    return {"succeeded": done, "failed": failed}


def _record(session: Session, tid: str, at: datetime, error: str | None) -> None:
    """Keep the tenant's result; a failure to keep it is logged and the run goes on with
    the next tenant (the alert then says the job is late)."""
    try:
        row = _row(session, tid)
        if error is None:
            set_fields(row, last_success_at=at)
        else:
            set_fields(row, last_failure_at=at, last_error=error)
        session.commit()
    except Exception as e:
        session.rollback()
        log.error("daily job result not saved for tenant %s: %s", tid, type(e).__name__)


def last_success(session: Session, tid: str) -> datetime | None:
    row = session.scalars(select(JobRun).where(JobRun.tenant_id == tid,
                                               JobRun.job == JOB)).first()
    return row.last_success_at if row is not None else None  # type: ignore[return-value]


def is_stale(session: Session, tid: str, now: datetime | None = None) -> bool:
    return _late(session, tid, last_success(session, tid), now or utc_now())


def _late(session: Session, tid: str, success: datetime | None, at: datetime) -> bool:
    """Late when the last success (or, never run, the tenant's creation) is older than
    STALE_HOURS: a new tenant is not late before its first day."""
    since = success or session.scalar(select(Tenant.created_at).where(Tenant.id == tid))
    return since is None or at - since > timedelta(hours=STALE_HOURS)


def check_stale(session: Session, now: datetime | None = None,
                tenant_id: str | None = None) -> list[str]:
    """Raise the late-job alert for each late tenant, or only `tenant_id` (a user's check
    button touches its own tenant only); once per tenant and day. Commits."""
    at = now or utc_now()
    day = riyadh_today(at)
    raised = []
    q: Select[Any] = select(Tenant.id).order_by(Tenant.id)
    if tenant_id is not None:
        q = q.where(Tenant.id == tenant_id)
    tids: list[str] = list(session.scalars(q))
    for tid in tids:
        if not is_stale(session, tid, at):
            continue
        try:
            with session.begin_nested():
                session.add(Alert(tenant_id=tid, kind="daily_job", topic=day.isoformat(),
                                  level="critical", message=STALE_AR.format(hours=STALE_HOURS),
                                  created_at=at))
            raised.append(tid)
        except IntegrityError:          # already raised today: the DB says so
            continue
    session.commit()
    return raised


def status(session: Session, tid: str, now: datetime | None = None) -> dict[str, Any]:
    success = last_success(session, tid)        # read once: both fields from one state
    return {"job": JOB, "last_success_at": success,
            "stale": _late(session, tid, success, now or utc_now()),
            "stale_after_hours": STALE_HOURS}
