"""Assets (licenses, contracts, documents with an expiry date) and their alerts."""
from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship, synonym

from app.db import Base
from app.models.tenancy import TenantScoped
from app.timeutil import riyadh_today, utc_now

# Asset kinds. Government licenses for now; contracts/documents arrive with P7.
# Asset kinds are not fixed here: app.portals.asset_kinds() lists them (one per Portal
# Adapter, plus the kinds tracked without a portal yet).

# The license's own state. `suspended` and `cancelled` come from the authority (set by a
# person today, by the daily robot feed later) and raise a critical alert at once.
# `in_renewal` («قيد التجديد») is the system's only (app/services/renewal_status.py): the
# renewal was submitted on the portal. `renewing` is the old daily check's, kept until it goes
# (docs/REVIEW_BACKLOG.md).
ASSET_STATUSES: tuple[str, ...] = ("active", "renewing", "expired", "suspended", "cancelled",
                                   "in_renewal")
IN_RENEWAL = "in_renewal"
# Statuses a person may set by hand (POST /assets/{id}/status); the others are the system's.
MANUAL_STATUSES: tuple[str, ...] = ("active", "suspended", "cancelled")
# One current license per branch and kind: a new one supersedes the old one. The kinds
# below are the exception (owner, 2026-12-14): "other" holds different documents of a branch
# (health certificate, permit, lease...), so a new one archives only the document the user
# explicitly picks as replaced (`supersedes_asset_id`), or none.
VERSIONED_EXCEPT: frozenset[str] = frozenset({"other"})


class Asset(TenantScoped, Base):
    __tablename__ = "assets"
    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    kind = Column(String, nullable=False)           # one of app.portals.asset_kinds()
    number = Column(String)
    issue_date = Column(Date)
    expiry_date = Column(Date, nullable=False)
    status = Column(String, default="active")      # one of ASSET_STATUSES
    source_file = Column(String)
    # Versions (license intake): a newer license of the same branch and kind archives this
    # row. Archived is not a status: the row keeps the state it had, and is never deleted.
    superseded_by_id = Column(Integer, ForeignKey("assets.id"), index=True)
    superseded_at = Column(DateTime)
    status_reason = Column(Text)                    # why it was suspended / cancelled
    # The status the license had when it became in_renewal; it comes back when the renewal
    # case is cancelled (app/services/renewal_status.py).
    status_before_renewal = Column(String(16))
    # Set when a renewal closed without a readable new expiry: no new renewal case until
    # the expiry is updated (app/services/expiry_missing.py).
    expiry_update_due_at = Column(DateTime)
    notes = Column(Text)                            # free notes (e.g. the master sheet's)
    branch = relationship("Branch", back_populates="assets")
    alerts = relationship("Alert", back_populates="asset")

    type = synonym("kind")  # pre-v2 name (licenses.type)

    @property
    def is_current(self) -> bool:
        return self.superseded_at is None

    def days_left(self, today: date | None = None) -> int:
        return (self.expiry_date - (today or riyadh_today())).days


# The Streamlit dashboard and the MVP services still say "License".
License = Asset


ALERT_KINDS: tuple[str, ...] = ("license", "violation", "violations_summary", "daily_job",
                                 "robot_console")


class Alert(TenantScoped, Base):
    """An alert about a license (`kind` license: asset_id set) or a municipal violation
    (`kind` violation: violation_id set, asset_id when the violation is linked). Readers of
    license alerts filter by kind, so a violation alert never stands in for one."""
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("asset_id IS NOT NULL OR violation_id IS NOT NULL "
                        "OR kind IN ('violations_summary', 'daily_job', 'robot_console')",
                        name="ck_alerts_target"),
        # One "daily job is late" alert per tenant and day (topic = the day), in the DB.
        Index("uq_alerts_daily_job_topic", "tenant_id", "topic", unique=True,
              sqlite_where=text("kind = 'daily_job'"),
              postgresql_where=text("kind = 'daily_job'")),
        # Robot console alerts (a reserved run that never started, a silent device): one per
        # topic (`start:<run>:<n>`, `offline:<console>:<time>`), in the DB.
        Index("uq_alerts_robot_console_topic", "tenant_id", "topic", unique=True,
              sqlite_where=text("kind = 'robot_console'"),
              postgresql_where=text("kind = 'robot_console'")),
        # One "new" and one "deadline" alert per violation, in the DB (not only in code).
        UniqueConstraint("violation_id", "topic", name="uq_alerts_violation_id_topic"),
    )
    id = Column(Integer, primary_key=True)
    kind = Column(String(32), nullable=False, default="license", server_default="license")
    asset_id = Column(Integer, ForeignKey("assets.id"))
    violation_id = Column(Integer, ForeignKey("violations.id"), index=True)
    topic = Column(String(64))      # a violation alert's topic: new / deadline / review
    level = Column(String, nullable=False)         # info / warn / escalate / critical
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utc_now)
    asset = relationship("Asset", back_populates="alerts")

    license_id = synonym("asset_id")  # pre-v2 names
    license = synonym("asset")
