"""Admin API: users and their roles (with scope), roles catalog, audit log.

Only tenant-wide admins (global `admin` grant). Every change is written to audit_log by the
services in the same transaction.
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.authz import permissions
from app.models import AuditLog, Role, User, UserRole
from app.services import audit
from app.services import users as user_svc
from app.services.access import Principal
from app.services.audit import Actor

from .deps import get_db, require_global
from .schemas import AuditEntryOut, GrantCreate, GrantOut, RoleOut, UserCreate, UserOut
from .schemas_common import DbId

router = APIRouter(prefix="/admin", tags=["admin"])

admin_only = require_global("users", "manage")
NEXT_CURSOR_HEADER = "X-Next-Cursor"

ERROR_STATUS = {"not_found": 404, "conflict": 409, "invalid": 422}


def _actor(principal: Principal) -> Actor:
    return Actor(principal.email, principal.user_id)


def _fail(e: user_svc.UserAdminError, db: Session) -> HTTPException:
    db.rollback()
    return HTTPException(ERROR_STATUS[e.kind], detail=str(e))


def _user_out(user: User, grants: list[dict[str, Any]]) -> UserOut:
    return UserOut(id=user.id, email=user.email, display_name=user.display_name,
                   is_active=user.is_active, linked=user.keycloak_sub is not None,
                   last_login_at=user.last_login_at, roles=[GrantOut(**g) for g in grants])


def _grant_out(db: Session, grant: UserRole) -> GrantOut:
    view = user_svc.grant_view(db, grant)
    return GrantOut(id=view["id"], role=view["role"], scope_type=view["scope_type"],
                    scope_code=view["scope_code"],
                    orphaned=view["scope_type"] != "global" and view["scope_code"] is None)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(principal: Principal = Depends(admin_only),
               db: Session = Depends(get_db)) -> list[RoleOut]:
    roles = db.query(Role).filter_by(tenant_id=principal.tenant_id).order_by(Role.id).all()
    return [RoleOut(key=r.key, name=r.name, permissions=permissions(r.key)) for r in roles]


@router.get("/users", response_model=list[UserOut])
def list_users(principal: Principal = Depends(admin_only),
               db: Session = Depends(get_db)) -> list[UserOut]:
    return [_user_out(u, grants)
            for u, grants in user_svc.users_with_grants(db, principal.tenant_id)]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, principal: Principal = Depends(admin_only),
                db: Session = Depends(get_db)) -> UserOut:
    """Pre-register a user by email so roles can be granted before their first login.
    Their Keycloak account is linked on first sign-in (verified email must match)."""
    try:
        user = user_svc.create_user(db, principal.tenant_id, body.email, body.display_name,
                                    _actor(principal))
    except user_svc.UserAdminError as e:
        raise _fail(e, db) from None
    db.commit()
    return _user_out(user, [])


@router.post("/users/{user_id}/roles", response_model=GrantOut, status_code=201)
def grant_role(user_id: DbId, body: GrantCreate, principal: Principal = Depends(admin_only),
               db: Session = Depends(get_db)) -> GrantOut:
    try:
        grant = user_svc.grant_role(db, principal.tenant_id, user_id, body.role,
                                    body.scope_type, body.scope_code, _actor(principal))
    except user_svc.UserAdminError as e:
        raise _fail(e, db) from None
    db.commit()
    return _grant_out(db, grant)


@router.delete("/users/{user_id}/roles/{grant_id}", status_code=204)
def revoke_role(user_id: DbId, grant_id: DbId, principal: Principal = Depends(admin_only),
                db: Session = Depends(get_db)) -> Response:
    try:
        user_svc.revoke_role(db, principal.tenant_id, user_id, grant_id, _actor(principal))
    except user_svc.UserAdminError as e:
        raise _fail(e, db) from None
    db.commit()
    return Response(status_code=204)


@router.get("/audit-log", response_model=list[AuditEntryOut])
def list_audit_log(response: Response, limit: int = Query(100, ge=1, le=500),
                   cursor: DbId | None = Query(None, description="X-Next-Cursor of the "
                                               "previous page: only older entries"),
                   principal: Principal = Depends(require_global("audit", "read")),
                   db: Session = Depends(get_db)) -> list[AuditLog]:
    """Newest first. When older entries remain, the header X-Next-Cursor carries the
    `cursor` of the next page; without the header this was the last page."""
    rows, next_cursor = audit.page(db, principal.tenant_id, limit, cursor)
    if next_cursor is not None:
        response.headers[NEXT_CURSOR_HEADER] = str(next_cursor)
    return rows
