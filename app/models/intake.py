"""License intake (docs/features/license-intake.md): a certificate that was uploaded and
read, waiting for its uploader to review the fields and confirm."""
from datetime import timedelta

from sqlalchemy import JSON, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String

from app.db import Base
from app.models.tenancy import TenantScoped
from app.timeutil import utc_now

DRAFT_TTL = timedelta(hours=24)


class LicenseDraft(TenantScoped, Base):
    """Nothing is created from a draft until its owner confirms it. It belongs to the user
    who uploaded the file and to one branch; it cannot be confirmed after `expires_at`."""
    __tablename__ = "license_drafts"
    __table_args__ = (Index("ix_license_drafts_tenant_id_created_by", "tenant_id",
                            "created_by"),)
    id = Column(Integer, primary_key=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    s3_key = Column(String(512), nullable=False)          # server-generated, random
    filename = Column(String(255), nullable=False)        # as uploaded, for display only
    content_type = Column(String(128), nullable=False)    # from the file's first bytes
    size = Column(Integer, nullable=False)
    extracted = Column(JSON, nullable=False)              # the extractor's fields, unverified
    created_at = Column(DateTime, nullable=False, default=utc_now)
    expires_at = Column(DateTime, nullable=False)
    confirmed_at = Column(DateTime)
    asset_id = Column(Integer, ForeignKey("assets.id"))   # the license it became
    file_deleted_at = Column(DateTime)                    # cleanup removed the unconfirmed file


class LicenseImport(TenantScoped, Base):
    """An uploaded Excel sheet, parsed and waiting for its uploader to commit it (POST
    /imports/licenses). `rows` holds the parsed cells (text only) and `plan` what the
    preview said each row would do; nothing is written to assets before the commit."""
    __tablename__ = "license_imports"
    __table_args__ = (Index("ix_license_imports_tenant_id_created_by", "tenant_id",
                            "created_by"),
                      CheckConstraint("kind IN ('licenses', 'master')", name="kind"))
    id = Column(Integer, primary_key=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    # What the sheet imports: licenses (POST /imports/licenses) or the master sheet of
    # branches and their licenses (POST /imports/master). Each route reads its own kind.
    kind = Column(String(16), nullable=False, default="licenses", server_default="licenses")
    filename = Column(String(255), nullable=False)        # as uploaded, for display only
    size = Column(Integer, nullable=False)
    rows = Column(JSON, nullable=False)
    plan = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    expires_at = Column(DateTime, nullable=False)
    committed_at = Column(DateTime)
    result = Column(JSON)                                 # the commit's counts
    purged_at = Column(DateTime)                          # cleanup emptied rows and plan
