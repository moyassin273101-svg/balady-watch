"""What a signed-in user may do, and on which branches.

Casbin (app.authz) answers "may this role do <action> on <resource>"; each grant's scope
(whole tenant / region / branch) limits where. A grant with global scope is required for
tenant-wide actions (running checks, managing users).
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.authz import permissions, role_allows
from app.models import Branch, User, UserRole
from app.services.users import scope_code


@dataclass(frozen=True)
class Grant:
    id: int
    role: str
    scope_type: str
    scope_code: str | None
    branch_ids: frozenset[int] | None      # None = every branch of the tenant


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

    def permissions(self) -> list[str]:
        return sorted({p for g in self.grants for p in permissions(g.role)})

    @property
    def actor_label(self) -> str:
        return self.email


def _branch_ids(session: Session, tenant_id: str, grant: UserRole) -> frozenset[int] | None:
    if grant.scope_type == "global":
        return None
    if grant.scope_type == "branch":
        return frozenset({grant.scope_id})
    rows = session.query(Branch.id).filter_by(tenant_id=tenant_id, region_id=grant.scope_id)
    return frozenset(r.id for r in rows)


def load_principal(session: Session, user: User) -> Principal:
    grants = session.query(UserRole).filter_by(tenant_id=user.tenant_id, user_id=user.id).all()
    return Principal(
        user_id=user.id, tenant_id=user.tenant_id, email=user.email,
        display_name=user.display_name,
        grants=tuple(Grant(id=g.id, role=g.role.key, scope_type=g.scope_type,
                           scope_code=scope_code(session, g),
                           branch_ids=_branch_ids(session, user.tenant_id, g))
                     for g in grants),
    )
