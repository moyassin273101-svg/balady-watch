"""Per-tenant case settings: which version of a renewal template new cases use (renewal v4
design §a). No row = the adapter's default version (v3 for the Balady renewal). Only an
admin changes it (app.services.renewal_version, audited); open cases keep their version."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.db import Base
from app.models.tenancy import TenantScoped
from app.timeutil import utc_now


class CaseSetting(TenantScoped, Base):
    __tablename__ = "case_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "template_kind",
                         name="uq_case_settings_tenant_id_template_kind"),
    )
    id = Column(Integer, primary_key=True)
    template_kind = Column(String(64), nullable=False)      # "balady_renewal"
    version = Column(Integer, nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"))
    updated_at = Column(DateTime, nullable=False, default=utc_now)
