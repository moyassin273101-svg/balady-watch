"""Platform users, roles, role grants (with scope) and the append-only audit log.

Keycloak only proves identity (`users.keycloak_sub`); what a user may do lives here and is
enforced with Casbin (app/authz.py).
"""
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.tenancy import TenantScoped

SCOPE_TYPES: tuple[str, ...] = ("global", "region", "branch")


class User(TenantScoped, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_id_email"),)
    id = Column(Integer, primary_key=True)
    email = Column(String(320), nullable=False)               # stored lower-case
    display_name = Column(String)
    # Keycloak `sub`; NULL until the user's first login links the account.
    keycloak_sub = Column(String(64), unique=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_login_at = Column(DateTime)
    # No delete cascade: grants are only removed through users.revoke_role (audited).
    roles = relationship("UserRole", back_populates="user", foreign_keys="UserRole.user_id")


class Role(TenantScoped, Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_roles_tenant_id_key"),)
    id = Column(Integer, primary_key=True)
    key = Column(String(64), nullable=False)                  # e.g. "branch_officer"
    name = Column(String, nullable=False)                     # Arabic label


class UserRole(TenantScoped, Base):
    """A role granted to a user, limited to the whole tenant, one region or one branch."""
    __tablename__ = "user_roles"
    __table_args__ = (
        CheckConstraint("scope_type IN ('global', 'region', 'branch')", name="scope_type"),
        CheckConstraint("(scope_type = 'global') = (scope_id IS NULL)", name="scope_id"),
        # One grant per (user, role, scope). Two partial indexes because scope_id is NULL for
        # global grants and NULLs never collide in a plain UNIQUE constraint (migration 0006).
        Index("uq_user_roles_global", "tenant_id", "user_id", "role_id", unique=True,
              sqlite_where=text("scope_id IS NULL"), postgresql_where=text("scope_id IS NULL")),
        Index("uq_user_roles_scoped", "tenant_id", "user_id", "role_id", "scope_type",
              "scope_id", unique=True, sqlite_where=text("scope_id IS NOT NULL"),
              postgresql_where=text("scope_id IS NOT NULL")),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    scope_type = Column(String(16), nullable=False)           # one of SCOPE_TYPES
    scope_id = Column(Integer)                                # regions.id / branches.id
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey("users.id"))      # NULL = CLI / system
    user = relationship("User", back_populates="roles", foreign_keys=[user_id])
    role = relationship("Role")


class AuditLog(TenantScoped, Base):
    """Append-only (database triggers reject UPDATE and DELETE; see migration 0005)."""
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    actor = Column(String(320), nullable=False)               # email, "cli" or "system"
    actor_user_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(64), nullable=False)               # e.g. "user_role.grant"
    entity = Column(String(64), nullable=False)               # e.g. "user_role"
    entity_id = Column(String(64))
    before = Column(JSON)
    after = Column(JSON)
    at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)   # naive UTC
    # "success", "denied" (a refused attempt) or "failed" (app/services/audit.py OUTCOMES)
    outcome = Column(String(16), nullable=False, default="success", server_default="success")
    # The API request (X-Request-ID) or, in the worker, the request that woke the workflow;
    # NULL for the CLI and for rows older than migration 0016.
    request_id = Column(String(64))
