"""Run the rules engine over stored licenses and persist alerts + renewal jobs."""
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app import rules
from app.models import Alert, Case, License, RenewalJob
from app.services import audit
from app.services.cases import open_due_cases
from app.services.robot_registry import ensure_robot_setup
from app.services.robots import sweep
from app.tenancy import current_tenant
from app.timeutil import riyadh_date, riyadh_day_bounds, riyadh_today, utc_now


def _alert_timestamp(day: date) -> datetime:
    """Timestamp for an alert raised on `day` (real time if `day` is today)."""
    now = utc_now()
    return now if riyadh_date(now) == day else datetime.combine(day, time.min)


def _already_alerted(session: Session, tenant_id: str, license_id: int, level: str,
                     day: date) -> bool:
    start, end = riyadh_day_bounds(day)
    return session.query(Alert.id).filter(
        Alert.tenant_id == tenant_id,
        Alert.license_id == license_id,
        Alert.level == level,
        Alert.created_at >= start,
        Alert.created_at < end,
        Alert.kind == "license",        # a violation alert never stands in for an expiry one
    ).first() is not None


def run_checks(session: Session, today: date | None = None,
               tenant_id: str | None = None, commit: bool = True) -> list[Alert]:
    """Evaluate every license, create alerts, and queue renewals. Commits unless
    commit=False (the caller commits).

    Re-running on the same day does not duplicate an alert of the same level
    for the same license.
    """
    day = today or riyadh_today()
    created: list[Alert] = []
    tid = current_tenant(tenant_id)
    for lic in session.query(License).filter(License.tenant_id == tid,
                                             License.superseded_at.is_(None)).all():
        result = rules.evaluate(lic, day)
        if not result:
            continue
        level, msg = result
        if level in rules.RENEWAL_LEVELS and lic.status == "active":
            session.add(RenewalJob(tenant_id=lic.tenant_id, license_id=lic.id))
            lic.status = "renewing"
        if _already_alerted(session, tid, lic.id, level, day):
            continue
        deps = rules.check_dependencies(lic)
        if deps:
            msg += " | ⚠ " + " ؛ ".join(deps)
        alert = Alert(tenant_id=lic.tenant_id, license_id=lic.id, level=level, message=msg,
                      created_at=_alert_timestamp(day))
        session.add(alert)
        created.append(alert)
    if commit:
        session.commit()
    else:
        session.flush()
    return created


def run_daily(session: Session, today: date | None = None, tenant_id: str | None = None,
              actor: audit.Actor = audit.SYSTEM) -> tuple[list[Alert], list[Case]]:
    """The daily check: alerts + legacy renewal jobs, then renewal cases for assets inside
    the 90-day window. One transaction on purpose: both are saved or neither, so a re-run
    after a failure sees the same state (pinned by test_run_daily_saves_alerts_and_cases_
    together). Commits."""
    try:
        alerts = run_checks(session, today, tenant_id, commit=False)
        opened = open_due_cases(session, today, tenant_id, commit=False, actor=actor)
        ensure_robot_setup(session, tenant_id)      # balady_main + robot definitions
        sweep(session, tenant_id, commit=False)     # time out runs that hold an account
        audit.record(session, current_tenant(tenant_id), actor, "check.run", "check",
                     after={"alerts": len(alerts), "cases_opened": [c.id for c in opened]})
    except Exception:
        session.rollback()
        raise
    session.commit()
    return alerts, opened
