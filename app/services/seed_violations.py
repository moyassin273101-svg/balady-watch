"""Fake Balady violations for the demo (`demo-seed`): linked, unlinked and needing review.
Numbers are invented (public repository); no national ID anywhere."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Asset, Violation
from app.timeutil import utc_now

ROWS = (  # (number, description, days ago, deadline in days, fine, status, invoice, review)
    ("DEMO-V-1001", "عدم تجديد اللوحة التجارية", 3, 27, "1500.00", "open", "unpaid", None),
    ("DEMO-V-1002", "مخالفة اشتراطات النظافة", 25, 5, "3000.00", "open", "unpaid", None),
    ("DEMO-V-1003", "عدم وجود شهادة صحية سارية", 40, -10, "500.00", "objected", "unpaid", None),
    ("DEMO-V-1004", "إشغال الرصيف دون ترخيص", 60, -30, "2000.00", "closed", "paid", None),
    ("DEMO-V-1005", None, 2, None, None, "open", "unpaid", "details_unread,shifted_columns"),
)


def seed_violations(session: Session, tid: str, today: date) -> None:
    licenses = session.query(Asset).filter(Asset.tenant_id == tid, Asset.number.is_not(None),
                                           Asset.superseded_at.is_(None)).order_by(Asset.id)
    linked = list(licenses.limit(4))
    now = utc_now()
    for i, (no, text, ago, deadline, fine, status, invoice, review) in enumerate(ROWS):
        asset = linked[i] if i < len(linked) and i != 2 else None   # 1003 stays unlinked
        session.add(Violation(
            tenant_id=tid, violation_no=no, description=text,
            detected_on=today - timedelta(days=ago),
            objection_deadline=today + timedelta(days=deadline) if deadline is not None else None,
            license_no=asset.number if asset else "DEMO-UNKNOWN-9",
            asset_id=asset.id if asset else None, branch_id=asset.branch_id if asset else None,
            municipality="بلدية تجريبية", regulation_item="1/1", repeat_count=1, units=1,
            status=status, fine_amount=Decimal(fine) if fine else None, invoice_status=invoice,
            needs_review=review is not None, review_reason=review,
            first_seen_at=now, last_seen_at=now))
