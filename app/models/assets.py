"""Assets (licenses, contracts, documents with an expiry date) and their alerts."""
from datetime import date, datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship, synonym

from app.db import Base
from app.models.tenancy import TenantScoped
from app.timeutil import riyadh_today

# Asset kinds. Government licenses for now; contracts/documents arrive with P7.
# Asset kinds are not fixed here: app.portals.asset_kinds() lists them (one per Portal
# Adapter, plus the kinds tracked without a portal yet).

ASSET_STATUSES: tuple[str, ...] = ("active", "renewing", "expired")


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
    branch = relationship("Branch", back_populates="assets")
    alerts = relationship("Alert", back_populates="asset")

    type = synonym("kind")  # pre-v2 name (licenses.type)

    def days_left(self, today: date | None = None) -> int:
        return (self.expiry_date - (today or riyadh_today())).days


# The Streamlit dashboard and the MVP services still say "License".
License = Asset


class Alert(TenantScoped, Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("assets.id"), nullable=False)
    level = Column(String, nullable=False)         # info / warn / escalate / critical
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    asset = relationship("Asset", back_populates="alerts")

    license_id = synonym("asset_id")  # pre-v2 names
    license = synonym("asset")
