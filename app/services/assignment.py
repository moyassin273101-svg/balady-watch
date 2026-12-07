"""Who gets a human task (DESIGN §2, §4): the template's default role, narrowest scope first.
The Assignment Matrix and delegations (P4) will be consulted here before the default role."""
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Branch, Role, User, UserRole

# The narrowest grant wins: the branch's own officer before a regional or global one.
_SCOPE_ORDER: dict[str, int] = {"branch": 0, "region": 1, "global": 2}


def _covers(grant: UserRole, branch: Branch) -> bool:
    if grant.scope_type == "branch":
        return grant.scope_id == branch.id
    if grant.scope_type == "region":
        return branch.region_id is not None and grant.scope_id == branch.region_id
    return grant.scope_type == "global"


def default_assignee(session: Session, tenant_id: str, roles: Sequence[str],
                     branch: Branch) -> User | None:
    """The first active user holding one of `roles` (in that order of preference) on the
    branch, or None. Ties go to the oldest grant, so the choice is stable."""
    for role in roles:
        grants = session.scalars(
            select(UserRole).join(Role, UserRole.role_id == Role.id)
            .join(User, UserRole.user_id == User.id)
            .where(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id,
                   User.tenant_id == tenant_id, Role.key == role, User.is_active.is_(True))
            .order_by(UserRole.id)).all()
        covering = [g for g in grants if _covers(g, branch)]
        if covering:
            return min(covering, key=lambda g: (_SCOPE_ORDER[g.scope_type], g.id)).user
    return None
