"""Tenants and the mixin that scopes every tenant-owned table."""
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.db import Base


class Tenant(Base):
    __tablename__ = "tenants"
    id = Column(String(64), primary_key=True)          # slug, e.g. "deraah"
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class TenantScoped:
    """Adds a required, indexed `tenant_id` FK. Set it explicitly on every insert and
    filter by it in every query (no default: a missing tenant must fail loudly)."""

    @declared_attr
    def tenant_id(cls) -> Mapped[str]:  # noqa: N805 - SQLAlchemy declared_attr signature
        return mapped_column(String(64), ForeignKey("tenants.id"), nullable=False, index=True)
