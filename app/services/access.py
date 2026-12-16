"""What a signed-in user may do, and on which branches.

Casbin (app.authz) answers "may this role do <action> on <resource>"; each grant's scope
(whole tenant / region / branch) limits where. A grant with global scope is required for
tenant-wide actions (running checks, managing users).
"""
import logging
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authz import permissions, role_allows
from app.models import Branch, Region, Role, User, UserRole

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

    def can_in_region(self, resource: str, action: str, region_id: int | None) -> bool:
        """A grant for the whole tenant, or for this region (a branch grant is not enough:
        it covers one branch, not the region). region_id=None needs a global grant."""
        return any(g.scope_type == "global" or (
            g.scope_type == "region" and region_id is not None
            and g.region_ids is not None and region_id in g.region_ids)
            for g in self._grants_for(resource, action))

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


def load_principal(session: Session, user: User) -> Principal:
    """The user's grants with their branch/region scope, in at most four queries (this runs
    on every request). A grant whose region/branch is gone gives nothing (fail closed).
    Keep in step with users.users_with_grants / scope_target (the admin view of grants)."""
    tid = user.tenant_id
    rows = (session.query(UserRole, Role.key).join(Role, UserRole.role_id == Role.id)
            .filter(UserRole.tenant_id == tid, Role.tenant_id == tid,
                    UserRole.user_id == user.id)
            .order_by(UserRole.id).all())
    region_ids = {g.scope_id for g, _ in rows if g.scope_type == "region"}
    branch_ids = {g.scope_id for g, _ in rows if g.scope_type == "branch"}
    regions = ({r.id: r.code for r in session.query(Region.id, Region.code)
                .filter(Region.tenant_id == tid, Region.id.in_(region_ids))}
               if region_ids else {})
    branches = ({b.id: (b.code, b.region_id) for b in
                 session.query(Branch.id, Branch.code, Branch.region_id)
                 .filter(Branch.tenant_id == tid, Branch.id.in_(branch_ids))}
                if branch_ids else {})
    in_region: dict[int, set[int]] = {rid: set() for rid in regions}
    if regions:
        for b in session.query(Branch.id, Branch.region_id).filter(
                Branch.tenant_id == tid, Branch.region_id.in_(set(regions))):
            in_region[b.region_id].add(b.id)

    grants: list[Grant] = []
    for g, role in rows:
        if g.scope_type == "global":
            grants.append(Grant(g.id, role, "global", None, None, None))
        elif g.scope_type == "region" and g.scope_id in regions:
            grants.append(Grant(g.id, role, "region", regions[g.scope_id],
                                frozenset(in_region[g.scope_id]), frozenset({g.scope_id})))
        elif g.scope_type == "branch" and g.scope_id in branches:
            code, region_id = branches[g.scope_id]
            grants.append(Grant(g.id, role, "branch", code, frozenset({g.scope_id}),
                                frozenset({region_id}) if region_id else frozenset()))
        else:
            log.warning("user_role %s points to a missing %s %s", g.id, g.scope_type,
                        g.scope_id)
    return Principal(user_id=user.id, tenant_id=tid, email=user.email,
                     display_name=user.display_name, grants=tuple(grants))


def rescoped(session: Session, principal: Principal) -> Principal:
    """The principal with its region grants' branches read again from the database now.
    load_principal() turns a region grant into the region's branch ids when the request
    starts; a branch moved to another region since would still count. Call this after the
    branch rows are locked (FOR UPDATE), before deciding on them. Global and branch grants
    are unchanged."""
    region_ids = {r for g in principal.grants if g.scope_type == "region"
                  for r in g.region_ids or ()}
    if not region_ids:
        return principal
    in_region: dict[int, set[int]] = {r: set() for r in region_ids}
    for branch_id, region_id in session.execute(select(Branch.id, Branch.region_id).where(
            Branch.tenant_id == principal.tenant_id, Branch.region_id.in_(region_ids))):
        in_region[region_id].add(branch_id)
    return replace(principal, grants=tuple(
        replace(g, branch_ids=frozenset().union(*(in_region[r] for r in g.region_ids or ())))
        if g.scope_type == "region" else g for g in principal.grants))
