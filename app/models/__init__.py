"""Database schema for Balady Watch (multi-tenant). Import models from here."""
from app.db import DB_URL, Base, SessionLocal, engine, init_db
from app.models.assets import (ASSET_KINDS, ASSET_STATUSES, LICENSE_TYPES, Alert, Asset,
                               License)
from app.models.auth import SCOPE_TYPES, AuditLog, Role, User, UserRole
from app.models.legacy import LEGACY_JOB_STATUSES, LegacyRenewalJob, RenewalJob
from app.models.org import Branch, Company, Region
from app.models.tenancy import Tenant, TenantScoped

__all__ = [
    "ASSET_KINDS", "ASSET_STATUSES", "Alert", "Asset", "AuditLog", "Base", "Branch", "Company",
    "DB_URL", "LEGACY_JOB_STATUSES", "LICENSE_TYPES", "LegacyRenewalJob", "License", "Region",
    "RenewalJob", "Role", "SCOPE_TYPES", "SessionLocal", "Tenant", "TenantScoped", "User",
    "UserRole", "engine", "init_db",
]
