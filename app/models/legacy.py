"""Legacy MVP renewal queue for UiPath, kept (never deleted) after the move to Cases (P2)."""
from datetime import datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text

from app.db import Base
from app.models.tenancy import TenantScoped

# done carries new_expiry_date; cancelled/escalated were added for v2 hand-over.
LEGACY_JOB_STATUSES: tuple[str, ...] = (
    "queued", "waiting_approval", "done", "failed", "cancelled", "escalated",
)


class LegacyRenewalJob(TenantScoped, Base):
    __tablename__ = "legacy_renewal_jobs"
    id = Column(Integer, primary_key=True)
    license_id = Column(Integer, ForeignKey("assets.id"), nullable=False)
    status = Column(String, default="queued")      # one of LEGACY_JOB_STATUSES
    new_expiry_date = Column(Date)                 # set when status == "done"
    log = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


RenewalJob = LegacyRenewalJob  # pre-v2 name
