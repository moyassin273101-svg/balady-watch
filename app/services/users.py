"""Platform users and role grants. Every change is written to audit_log; callers commit.

Keycloak proves who someone is (`sub`, verified email). Roles and their scope are only
ever changed here, by an admin (API) or `python cli.py create-admin`.
"""
import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authz import ROLES
from app.models import SCOPE_TYPES, Branch, Region, Role, User, UserRole
from app.services import audit
from app.services.tenants import ensure_tenant
from app.tenancy import current_tenant
from app.timeutil import utc_now

LOGIN_TOUCH_EVERY = timedelta(minutes=5)   # avoid a DB write on every request
# Pre-registered emails must match Keycloak's verified email exactly, so reject typos early.
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")


class UserAdminError(Exception):
    """Arabic message for users; kind is not_found | conflict | invalid."""

    def __init__(self, message: str, kind: str) -> None:
        super().__init__(message)
        self.kind = kind


class IdentityError(Exception):
    """A valid Keycloak identity that cannot be mapped to a platform user (Arabic)."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


def ensure_roles(session: Session, tenant_id: str | None = None) -> dict[str, Role]:
    """Make sure the tenant has every role in app.authz.ROLES. Flushes."""
    tid = current_tenant(tenant_id)
    existing = {r.key: r for r in session.query(Role).filter_by(tenant_id=tid)}
    for key, name in ROLES.items():
        if key not in existing:
            existing[key] = Role(tenant_id=tid, key=key, name=name)
            session.add(existing[key])
    session.flush()
    return existing


def get_user(session: Session, tenant_id: str, user_id: int) -> User:
    user = session.query(User).filter_by(tenant_id=tenant_id, id=user_id).one_or_none()
    if user is None:
        raise UserAdminError("المستخدم غير موجود", "not_found")
    return user


def grant_view(session: Session, grant: UserRole) -> dict[str, Any]:
    """JSON-friendly description of a grant (audit before/after)."""
    return {"id": grant.id, "user_id": grant.user_id, "role": grant.role.key,
            "scope_type": grant.scope_type, "scope_code": scope_code(session, grant)}


def users_with_grants(session: Session, tenant_id: str) -> list[tuple[User, list[dict]]]:
    """Every user of the tenant with their grants, in a fixed number of queries. A grant
    whose region/branch no longer exists is marked orphaned (it gives no access)."""
    users = session.query(User).filter_by(tenant_id=tenant_id).order_by(User.email).all()
    grants = (session.query(UserRole, Role.key).join(Role, UserRole.role_id == Role.id)
              .filter(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id)
              .order_by(UserRole.id).all())
    codes = {
        "region": dict(session.query(Region.id, Region.code).filter_by(tenant_id=tenant_id)),
        "branch": dict(session.query(Branch.id, Branch.code).filter_by(tenant_id=tenant_id)),
    }
    by_user: dict[int, list[dict]] = {u.id: [] for u in users}
    for g, role_key in grants:
        code = None if g.scope_type == "global" else codes[g.scope_type].get(g.scope_id)
        by_user.setdefault(g.user_id, []).append({
            "id": g.id, "role": role_key, "scope_type": g.scope_type, "scope_code": code,
            "orphaned": g.scope_type != "global" and code is None})
    return [(u, by_user[u.id]) for u in users]


def scope_target(session: Session, grant: UserRole) -> Region | Branch | None:
    """The region/branch a grant is limited to (same tenant); None for global grants or
    when the target no longer exists. Same rules as access.load_principal (enforcement)."""
    if grant.scope_type == "global":
        return None
    model = Region if grant.scope_type == "region" else Branch
    return session.query(model).filter_by(tenant_id=grant.tenant_id,
                                          id=grant.scope_id).one_or_none()


def scope_code(session: Session, grant: UserRole) -> str | None:
    target = scope_target(session, grant)
    return target.code if target is not None else None


def create_user(session: Session, tenant_id: str, email: str, display_name: str | None,
                actor: audit.Actor) -> User:
    """Pre-register a user (by email) so roles can be granted before their first login."""
    email = normalize_email(email)
    if not EMAIL_RE.fullmatch(email):
        raise UserAdminError("البريد الإلكتروني غير صحيح", "invalid")
    if session.query(User).filter_by(tenant_id=tenant_id, email=email).count():
        raise UserAdminError(f"المستخدم {email} موجود بالفعل", "conflict")
    user = User(tenant_id=tenant_id, email=email, display_name=display_name, is_active=True)
    session.add(user)
    session.flush()
    audit.record(session, tenant_id, actor, "user.create", "user", user.id,
                 after={"email": email, "display_name": display_name})
    return user


def _resolve_scope(session: Session, tenant_id: str, scope_type: str,
                   code: str | None) -> int | None:
    if scope_type not in SCOPE_TYPES:
        raise UserAdminError("يجب أن يكون نطاق الصلاحية global أو region أو branch", "invalid")
    if scope_type == "global":
        if code:
            raise UserAdminError("الصلاحية العامة لا تحمل رمز منطقة أو فرع", "invalid")
        return None
    if not code:
        raise UserAdminError("يجب تحديد رمز المنطقة أو الفرع", "invalid")
    model = Region if scope_type == "region" else Branch
    row = session.query(model).filter_by(tenant_id=tenant_id, code=code).one_or_none()
    if row is None:
        label = "المنطقة" if scope_type == "region" else "الفرع"
        raise UserAdminError(f"{label} {code} غير موجود", "not_found")
    return row.id


DUPLICATE_GRANT_INDEXES = ("uq_user_roles_global", "uq_user_roles_scoped")


def _is_duplicate_grant(error: IntegrityError) -> bool:
    """True only for the user_roles unique indexes (Postgres names the index; SQLite names
    the table in "UNIQUE constraint failed: user_roles...")."""
    diag = getattr(error.orig, "diag", None)
    if diag is not None and getattr(diag, "constraint_name", None):
        return diag.constraint_name in DUPLICATE_GRANT_INDEXES
    return "UNIQUE constraint failed: user_roles." in str(error.orig)


def _has_grant(session: Session, tenant_id: str, user_id: int, role_id: int,
               scope_type: str, scope_id: int | None) -> bool:
    return bool(session.query(UserRole).filter_by(
        tenant_id=tenant_id, user_id=user_id, role_id=role_id, scope_type=scope_type,
        scope_id=scope_id).count())


def grant_role(session: Session, tenant_id: str, user_id: int, role_key: str,
               scope_type: str, scope_code_: str | None, actor: audit.Actor) -> UserRole:
    user = get_user(session, tenant_id, user_id)
    if role_key in ROLES:
        ensure_roles(session, tenant_id)    # a role added in code (e.g. robot_operator)
    role = session.query(Role).filter_by(tenant_id=tenant_id, key=role_key).one_or_none()
    if role is None:
        raise UserAdminError(f"الدور {role_key} غير موجود", "invalid")
    scope_id = _resolve_scope(session, tenant_id, scope_type, scope_code_)
    if _has_grant(session, tenant_id, user.id, role.id, scope_type, scope_id):
        raise UserAdminError("لدى المستخدم هذا الدور على النطاق نفسه بالفعل", "conflict")
    grant = UserRole(tenant_id=tenant_id, user_id=user.id, role_id=role.id,
                     scope_type=scope_type, scope_id=scope_id, created_by=actor.user_id)
    try:
        with session.begin_nested():   # a parallel identical grant loses on the unique index
            session.add(grant)
            session.flush()
    except IntegrityError as e:
        if not _is_duplicate_grant(e):
            raise                      # FK/CHECK failures are bugs, not "already granted"
        raise UserAdminError("لدى المستخدم هذا الدور على النطاق نفسه بالفعل",
                             "conflict") from None
    audit.record(session, tenant_id, actor, "user_role.grant", "user_role", grant.id,
                 after={**grant_view(session, grant), "email": user.email})
    return grant


def _other_active_global_admin_grants(session: Session, tenant_id: str, grant_id: int) -> int:
    """Global admin grants of active users, other than grant_id. Counting grants (not other
    users) lets an admin who holds a duplicate copy drop it — the copy migration 0006 asks
    operators to revoke — while still refusing to remove the tenant's last admin."""
    return (session.query(UserRole.id).join(User, UserRole.user_id == User.id)
            .join(Role, UserRole.role_id == Role.id)
            .filter(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id,
                    Role.key == "admin", UserRole.scope_type == "global",
                    User.is_active.is_(True), UserRole.id != grant_id)
            .count())


def _lock_global_admin_grants(session: Session, tenant_id: str) -> None:
    """Serialize last-admin checks: on Postgres two admins revoking each other at once
    would otherwise both see the other one and leave no admin. The second transaction waits
    here and then counts what the first left behind. (SQLite already serializes writers.)"""
    (session.query(UserRole.id).join(Role, UserRole.role_id == Role.id)
     .filter(UserRole.tenant_id == tenant_id, Role.tenant_id == tenant_id,
             Role.key == "admin", UserRole.scope_type == "global")
     .order_by(UserRole.id)            # one lock order for everyone: no deadlocks
     .with_for_update(of=UserRole).all())


def _find_grant(session: Session, tenant_id: str, user_id: int,
                grant_id: int) -> UserRole | None:
    return (session.query(UserRole).filter_by(tenant_id=tenant_id, user_id=user_id,
                                              id=grant_id)
            .populate_existing().one_or_none())


def revoke_role(session: Session, tenant_id: str, user_id: int, grant_id: int,
                actor: audit.Actor) -> None:
    user = get_user(session, tenant_id, user_id)
    grant = _find_grant(session, tenant_id, user.id, grant_id)
    is_global_admin = (grant is not None and grant.role.key == "admin"
                       and grant.scope_type == "global")
    if is_global_admin:
        # Only admin revokes contend for the lock; re-read the grant once we hold it.
        _lock_global_admin_grants(session, tenant_id)
        grant = _find_grant(session, tenant_id, user.id, grant_id)
    if grant is None:
        raise UserAdminError("هذه الصلاحية غير موجودة لدى المستخدم", "not_found")
    if (is_global_admin and user.is_active
            and not _other_active_global_admin_grants(session, tenant_id, grant.id)):
        raise UserAdminError("يجب أن يبقى مدير نظام واحد على الأقل — أضف مديرًا آخر أولًا",
                             "conflict")
    before = {**grant_view(session, grant), "email": user.email}
    session.delete(grant)
    session.flush()
    audit.record(session, tenant_id, actor, "user_role.revoke", "user_role", grant_id,
                 before=before)


def create_admin(session: Session, email: str, display_name: str | None = None,
                 tenant_id: str | None = None) -> tuple[User, bool]:
    """CLI bootstrap: make `email` a global admin (creating the user if needed).
    Returns (user, granted) where granted is False if they already were one. Flushes."""
    tid = ensure_tenant(session, tenant_id).id
    ensure_roles(session, tid)
    email = normalize_email(email)
    user = session.query(User).filter_by(tenant_id=tid, email=email).one_or_none()
    if user is None:
        user = create_user(session, tid, email, display_name, audit.CLI)
    already = (session.query(UserRole).join(Role, UserRole.role_id == Role.id)
               .filter(UserRole.tenant_id == tid, Role.tenant_id == tid,
                       UserRole.user_id == user.id, Role.key == "admin",
                       UserRole.scope_type == "global").count())
    if already:
        return user, False
    grant_role(session, tid, user.id, "admin", "global", None, audit.CLI)
    return user, True


def _find_by_sub(session: Session, sub: str) -> User | None:
    return session.query(User).filter_by(keycloak_sub=sub).one_or_none()


def _find_by_email(session: Session, tenant_id: str, email: str) -> User | None:
    return session.query(User).filter_by(tenant_id=tenant_id, email=email).one_or_none()


def _link_or_create(session: Session, tenant_id: str, sub: str, email: str,
                    name: str | None) -> User:
    """Link a pre-registered user by email, or create one. Safe when parallel first requests
    race: the loser sees an IntegrityError (savepoint rolled back) or a 0-row conditional
    UPDATE, and re-reads the winner's row."""
    user = _find_by_email(session, tenant_id, email)
    if user is not None:
        if user.keycloak_sub not in (None, sub):
            raise IdentityError("هذا البريد مرتبط بحساب دخول آخر — تواصل مع مدير النظام")
        if user.keycloak_sub is None:
            linked = (session.query(User)
                      .filter(User.id == user.id, User.keycloak_sub.is_(None))
                      .update({User.keycloak_sub: sub}, synchronize_session=False))
            session.refresh(user)
            if linked:
                audit.record(session, tenant_id, audit.SYSTEM, "user.link", "user", user.id,
                             after={"email": email, "keycloak_sub": sub})
            elif user.keycloak_sub != sub:
                raise IdentityError("هذا البريد مرتبط بحساب دخول آخر — تواصل مع مدير النظام")
        return user
    try:
        with session.begin_nested():
            user = User(tenant_id=tenant_id, email=email, keycloak_sub=sub, is_active=True,
                        display_name=name)
            session.add(user)
            session.flush()
            audit.record(session, tenant_id, audit.SYSTEM, "user.first_login", "user",
                         user.id, after={"email": email, "keycloak_sub": sub})
            session.flush()
    except IntegrityError:
        # A parallel request created (or linked) this identity first.
        user = _find_by_sub(session, sub)
        if user is None or user.tenant_id != tenant_id:
            raise IdentityError("هذا البريد مرتبط بحساب دخول آخر — تواصل مع مدير النظام") from None
    return user


def sync_login(session: Session, tenant_id: str, claims: dict[str, Any],
               now: datetime | None = None) -> User:
    """Map a verified Keycloak token to a platform user (just-in-time). Flushes.

    By `sub` first; else link a pre-registered user by *verified* email; else create a user
    with no roles (an admin grants them). Never reads roles from the token.
    """
    now = now or utc_now()
    sub = claims["sub"]
    user = _find_by_sub(session, sub)
    if user is None:
        email = normalize_email(claims.get("email") or "")
        if not email or claims.get("email_verified") is not True:
            raise IdentityError("يجب تأكيد بريدك الإلكتروني في حساب الدخول")
        user = _link_or_create(session, tenant_id, sub, email, claims.get("name"))
    if user.tenant_id != tenant_id:
        raise IdentityError("هذا الحساب تابع لجهة أخرى")
    if not user.display_name and claims.get("name"):
        user.display_name = claims["name"]
    if user.last_login_at is None or now - user.last_login_at > LOGIN_TOUCH_EVERY:
        user.last_login_at = now
    session.flush()
    return user
