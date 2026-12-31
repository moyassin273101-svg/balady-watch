"""Alerts about municipal violations (SNAPSHOT_CONTRACT.md §6; architect's rules 2026-12-24).

- One alert per (violation, topic) in the DB: `new`, `deadline`, `review`, `unpaid_fine`,
  `repeat`. A second insert hits the unique key and is skipped, so a repeated page or run
  never alerts twice.
- The first import alerts no `new`, `review`, `unpaid_fine` or `repeat`: one summary alert for
  the run instead (it counts them), and the objection deadlines within 7 days.
- `unpaid_fine` (invoice unpaid and a fine above zero) and `repeat` (repeat count of
  REPEAT_FROM or more, escalated) are raised when a violation comes into that state, as `new`
  is raised when it is first seen: what the first import already stored that way stays in
  the summary and never floods a later run (docs/DECISIONS.md 2026-12-31).
- A deadline the platform does not trust (the row needs review) never drives a deadline alert.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Alert, Violation, ViolationRun
from app.services.masar_work import set_fields
from app.violation_rules import REPEAT_FROM, repeated, unpaid_fine

DEADLINE_DAYS = 7
NEW_AR = "مخالفة بلدية جديدة رقم {no}"
DEADLINE_AR = "ينتهي موعد الاعتراض على المخالفة رقم {no} في {day}"
REVIEW_AR = "المخالفة رقم {no} تحتاج مراجعة: قراءة الروبوت غير موثوقة ({why})"
UNPAID_AR = "غرامة غير مسددة على المخالفة رقم {no} بقيمة {amount} ريال"
REPEAT_AR = "المخالفة رقم {no} مكررة (عدد مرات التكرار: {count})"
SUMMARY_AR = ("أول استيراد لمخالفات بلدي: {total} مخالفة، منها {unlinked} غير مربوطة برخصة "
              "و{review} تحتاج مراجعة و{unpaid} بغرامة غير مسددة و{repeat} مكررة")
LEVELS = {"new": "warn", "deadline": "escalate", "review": "info", "unpaid_fine": "warn",
          "repeat": "escalate"}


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


def money_state(row: Violation) -> tuple[bool, bool]:
    """(the fine is unpaid, the violation is a repeat) as the row stands now.
    (False, False) on a new row: both rules take unset values."""
    return unpaid_fine(row.invoice_status, row.fine_amount), repeated(row.repeat_count)


def after_item(session: Session, row: Violation, created: bool, first_import: bool,
               today: date, at: datetime, before: tuple[bool, bool] = (False, False)) -> None:
    """The alerts one stored item calls for. `before` is money_state() of the row before
    this item was written: only a violation that comes into the state alerts."""
    if not first_import:
        unpaid, repeat = money_state(row)
        if unpaid and not before[0]:
            _add(session, row, "unpaid_fine", UNPAID_AR.format(
                no=row.violation_no, amount=f"{row.fine_amount:.2f}"), at)
        if repeat and not before[1]:
            _add(session, row, "repeat", REPEAT_AR.format(
                no=row.violation_no, count=row.repeat_count), at)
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
    v = Violation.__table__.c           # typed columns (the models' are untyped for mypy)
    text = SUMMARY_AR.format(total=rows.count(),
                             unlinked=rows.filter(Violation.asset_id.is_(None)).count(),
                             review=rows.filter(Violation.needs_review.is_(True)).count(),
                             unpaid=rows.filter(v.invoice_status == "unpaid",
                                                v.fine_amount > 0).count(),
                             repeat=rows.filter(v.repeat_count >= REPEAT_FROM).count())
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
