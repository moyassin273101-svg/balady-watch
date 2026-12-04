"""Run the rules engine over stored licenses and persist alerts + renewal jobs."""
from datetime import date

from sqlalchemy.orm import Session

from app import rules
from app.models import Alert, License, RenewalJob


def run_checks(session: Session, today: date | None = None) -> list[Alert]:
    """Evaluate every license, create alerts, and queue renewals. Commits."""
    created: list[Alert] = []
    for lic in session.query(License).all():
        result = rules.evaluate(lic, today)
        if not result:
            continue
        level, msg = result
        deps = rules.check_dependencies(lic)
        if deps:
            msg += " | ⚠ " + " ؛ ".join(deps)
        alert = Alert(license_id=lic.id, level=level, message=msg)
        session.add(alert)
        created.append(alert)
        if level in rules.RENEWAL_LEVELS and lic.status == "active":
            session.add(RenewalJob(license_id=lic.id))
            lic.status = "renewing"
    session.commit()
    return created
