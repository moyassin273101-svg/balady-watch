"""Alerts about municipal violations (SNAPSHOT_CONTRACT.md §6; architect's rules 2026-12-24).

- One alert per (violation, topic) in the DB: `new`, `deadline`, `review`. A second insert hits
  the unique key and is skipped, so a repeated page or run never alerts twice.
- The first import alerts no `new` and no `review`: one summary alert for the run instead, and
  the objection deadlines within 7 days.
- A deadline the platform does not trust (the row needs review) never drives a deadline alert.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Alert, Violation, ViolationRun
from app.services.masar_work import set_fields

DEADLINE_DAYS = 7
NEW_AR = "مخالفة بلدية جديدة رقم {no}"
DEADLINE_AR = "ينتهي موعد الاعتراض على المخالفة رقم {no} في {day}"
REVIEW_AR = "المخالفة رقم {no} تحتاج مراجعة: قراءة الروبوت غير موثوقة ({why})"
SUMMARY_AR = ("أول استيراد لمخالفات بلدي: {total} مخالفة، منها {unlinked} غير مربوطة برخصة "
              "و{review} تحتاج مراجعة")
LEVELS = {"new": "warn", "deadline": "escalate", "review": "info"}


def _add(session: Session, row: Violation, topic: str, message: str, at: datetime) -> None:
    alert = Alert(tenant_id=row.tenant_id, kind="violation", asset_id=row.asset_id,
                  violation_id=row.id, topic=topic, level=LEVELS[topic], message=message,
                  created_at=at)
    try:
        with session.begin_nested():
            session.add(alert)
    except IntegrityError:          # already alerted for this topic: the DB says so
        return
    if topic == "new":
        set_fields(row, alerted_at=at)
    elif topic == "deadline":
        set_fields(row, deadline_alerted_at=at)


def deadline_soon(row: Violation, today: date) -> bool:
    deadline: date | None = row.objection_deadline  # type: ignore[assignment]
    return bool(row.status == "open" and not row.needs_review and deadline is not None
                and today <= deadline <= today + timedelta(days=DEADLINE_DAYS))


def after_item(session: Session, row: Violation, created: bool, first_import: bool,
               today: date, at: datetime) -> None:
    """The alerts one stored item calls for."""
    if not first_import:
        if created:
            _add(session, row, "new", NEW_AR.format(no=row.violation_no), at)
        if row.needs_review:
            _add(session, row, "review",
                 REVIEW_AR.format(no=row.violation_no, why=row.review_reason or "-"), at)
    if deadline_soon(row, today):
        _add(session, row, "deadline", DEADLINE_AR.format(
            no=row.violation_no, day=row.objection_deadline.isoformat()), at)


def summary(session: Session, run: ViolationRun, at: datetime) -> None:
    """The first import's one summary alert, kept up to date page by page."""
    # Locked: two pages of the first import at once never make two summary alerts.
    run = session.scalars(select(ViolationRun).where(ViolationRun.tenant_id == run.tenant_id,
                                                     ViolationRun.id == run.id)
                          .with_for_update().execution_options(populate_existing=True)).one()
    rows = session.query(Violation).filter(Violation.tenant_id == run.tenant_id)
    text = SUMMARY_AR.format(total=rows.count(),
                             unlinked=rows.filter(Violation.asset_id.is_(None)).count(),
                             review=rows.filter(Violation.needs_review.is_(True)).count())
    alert = session.scalars(select(Alert).where(
        Alert.tenant_id == run.tenant_id, Alert.id == run.summary_alert_id)).first() \
        if run.summary_alert_id else None
    if alert is None:
        alert = Alert(tenant_id=run.tenant_id, kind="violations_summary", level="info",
                      message=text, created_at=at)
        session.add(alert)
        session.flush()
        run.summary_alert_id = alert.id
    else:
        alert.message = text
