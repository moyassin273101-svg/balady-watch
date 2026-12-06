"""Run the rules engine over stored licenses and persist alerts + renewal jobs."""
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app import rules
from app.models import Alert, License, RenewalJob
from app.tenancy import current_tenant


def _alert_timestamp(day: date) -> datetime:
    """Timestamp for an alert raised on `day` (real time if `day` is today)."""
    now = datetime.utcnow()
    return now if now.date() == day else datetime.combine(day, time.min)


def _already_alerted(session: Session, tenant_id: str, license_id: int, level: str,
                     day: date) -> bool:
    start = datetime.combine(day, time.min)
    end = start + timedelta(days=1)
    return session.query(Alert.id).filter(
        Alert.tenant_id == tenant_id,
        Alert.license_id == license_id,
        Alert.level == level,
        Alert.created_at >= start,
        Alert.created_at < end,
    ).first() is not None


def run_checks(session: Session, today: date | None = None,
               tenant_id: str | None = None) -> list[Alert]:
    """Evaluate every license, create alerts, and queue renewals. Commits.

    Re-running on the same day does not duplicate an alert of the same level
    for the same license.
    """
    day = today or date.today()
    created: list[Alert] = []
    tid = current_tenant(tenant_id)
    for lic in session.query(License).filter(License.tenant_id == tid).all():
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
    session.commit()
    return created
