"""Municipal violations read from Balady by the snapshot robot (docs/rpa/SNAPSHOT_CONTRACT.md).

One row per (tenant, violation number). A row with a fault the platform will not guess at is
kept with `needs_review` and its reason; a fault never overwrites a value already stored.
`asset_id`/`branch_id` are set when the license number matches a current license; an
unlinked row is visible to global scope only. A free-text field that holds a
national ID is never stored.
`cr_number` is the Commercial Register that was fined, as the portal shows it on the
violation: a company has several, so it never identifies a company, a branch or a license.
"""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.db import Base
from app.models.tenancy import TenantScoped

VIOLATION_STATUSES: tuple[str, ...] = ("open", "objected", "closed")
INVOICE_STATUSES: tuple[str, ...] = ("unpaid", "paid", "none")


class Violation(TenantScoped, Base):
    __tablename__ = "violations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "violation_no", name="uq_violations_tenant_id_violation_no"),
    )
    id = Column(Integer, primary_key=True)
    violation_no = Column(String(64), nullable=False)
    description = Column(Text)
    detected_on = Column(Date)
    license_no = Column(String(64))
    asset_id = Column(Integer, ForeignKey("assets.id"), index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), index=True)
    municipality = Column(String(200))
    regulation_item = Column(String(500))
    repeat_count = Column(Integer)
    units = Column(Integer)
    objection_deadline = Column(Date)
    status = Column(String(16))
    fine_amount = Column(Numeric(14, 2))
    invoice_status = Column(String(16))
    invoice_no = Column(String(64))
    cr_number = Column(String(10))
    establishment_name = Column(String(200))
    license_type = Column(String(100))
    notes = Column(Text)
    raw_status = Column(String(100))            # the portal's own words for the status
    needs_review = Column(Boolean, nullable=False, default=False)
    review_reason = Column(String(200))
    first_seen_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, nullable=False)
    alerted_at = Column(DateTime)               # the "new violation" alert
    deadline_alerted_at = Column(DateTime)      # the "objection deadline within 7 days" alert
    # The `unpaid_fine` and `repeat` alerts have no column: the alert row is the record.


class ViolationRun(TenantScoped, Base):
    """One robot run (its `run_key`) per tenant: the first run ever is the first import
    (one summary alert, no flood); the unique key makes a repeated page idempotent."""
    __tablename__ = "violation_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "run_key", name="uq_violation_runs_tenant_id_run_key"),
    )
    id = Column(Integer, primary_key=True)
    run_key = Column(String(64), nullable=False)
    first_import = Column(Boolean, nullable=False)
    summary_alert_id = Column(Integer, ForeignKey("alerts.id"))
    created_at = Column(DateTime, nullable=False)
