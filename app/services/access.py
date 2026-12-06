"""What a signed-in user may do, and on which branches.

Casbin (app.authz) answers "may this role do <action> on <resource>"; each grant's scope
(whole tenant / region / branch) limits where. A grant with global scope is required for
tenant-wide actions (running checks, managing users).
"""
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.authz import permissions, role_allows
from app.models import Branch, User, UserRole
from app.services.users import scope_target

log = logging.getLogger("balady_watch.access")


@dataclass(frozen=True)
class Grant:
    id: int
    role: str
    scope_type: str
    scope_code: str | None
    branch_ids: frozenset[int] | None      # None = every branch of the tenant
    region_ids: frozenset[int] | None      # None = every region of the tenant


@dataclass(frozen=True)
class Principal:
    user_id: int
    tenant_id: str
    email: str
    display_name: str | None
    grants: tuple[Grant, ...]

    def _grants_for(self, resource: str, action: str) -> list[Grant]:
        return [g for g in self.grants if role_allows(g.role, resource, action)]

    def can(self, resource: str, action: str, branch_id: int | None = None) -> bool:
        """branch_id=None asks for the whole tenant (a global grant)."""
        for g in self._grants_for(resource, action):
            if g.branch_ids is None or (branch_id is not None and branch_id in g.branch_ids):
                return True
        return False

    def can_any(self, resource: str, action: str) -> bool:
        return bool(self._grants_for(resource, action))

    def branch_scope(self, resource: str, action: str) -> frozenset[int] | None:
        """Branch ids the user may act on; None = all of the tenant's branches."""
        ids: set[int] = set()
        for g in self._grants_for(resource, action):
            if g.branch_ids is None:
                return None
            ids |= g.branch_ids
        return frozenset(ids)

    def region_scope(self, resource: str, action: str) -> frozenset[int] | None:
        """Region ids the user may see; None = all. A branch grant shows its region."""
        ids: set[int] = set()
        for g in self._grants_for(resource, action):
            if g.region_ids is None:
                return None
            ids |= g.region_ids
        return frozenset(ids)

    def permissions(self) -> list[str]:
        return sorted({p for g in self.grants for p in permissions(g.role)})


def _grant(session: Session, grant: UserRole) -> Grant | None:
    if grant.scope_type == "global":
        return Grant(id=grant.id, role=grant.role.key, scope_type="global", scope_code=None,
                     branch_ids=None, region_ids=None)
    target = scope_target(session, grant)
    if target is None:          # region/branch gone: the grant gives nothing (fail closed)
        log.warning("user_role %s points to a missing %s %s", grant.id, grant.scope_type,
                    grant.scope_id)
        return None
    if isinstance(target, Branch):
        branch_ids = frozenset({target.id})
        region_ids = frozenset({target.region_id}) if target.region_id else frozenset()
    else:
        rows = session.query(Branch.id).filter_by(tenant_id=grant.tenant_id,
                                                  region_id=target.id)
        branch_ids = frozenset(r.id for r in rows)
        region_ids = frozenset({target.id})
    return Grant(id=grant.id, role=grant.role.key, scope_type=grant.scope_type,
                 scope_code=target.code, branch_ids=branch_ids, region_ids=region_ids)


def load_principal(session: Session, user: User) -> Principal:
    rows = session.query(UserRole).filter_by(tenant_id=user.tenant_id, user_id=user.id).all()
    grants = tuple(g for g in (_grant(session, r) for r in rows) if g is not None)
    return Principal(user_id=user.id, tenant_id=user.tenant_id, email=user.email,
                     display_name=user.display_name, grants=grants)
