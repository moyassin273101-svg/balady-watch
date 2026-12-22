"""Roles, grants with scope, first-login linking and the audit trail (services level)."""
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from app.authz import POLICY, ROLES, permissions, role_allows
from app.models import AuditLog, Branch, Region, Role, User, UserRole
from app.services import audit
from app.services.access import load_principal
from app.services.users import (
    IdentityError,
    UserAdminError,
    create_admin,
    create_user,
    ensure_roles,
    grant_role,
    revoke_role,
    sync_login,
)
from app.tenancy import DEFAULT_TENANT_ID as T

# --- Casbin policy --------------------------------------------------------------------


def test_policy_only_names_known_roles() -> None:
    assert {role for role, _, _ in POLICY} <= set(ROLES)


def test_admin_can_do_anything_and_others_are_least_privilege() -> None:
    assert role_allows("admin", "users", "manage")
    assert role_allows("viewer", "assets", "read")
    assert not role_allows("viewer", "assets", "create")
    assert not role_allows("branch_officer", "checks", "run")
    assert not role_allows("licensing_manager", "users", "manage")
    assert not role_allows("unknown", "assets", "read")
    for role in ROLES:
        if role != "admin":
            assert not role_allows(role, "users", "manage"), role
            assert not role_allows(role, "audit", "read"), role


def test_permissions_listing() -> None:
    assert "assets:create" in permissions("branch_officer")
    assert permissions("admin") == ["*:*", "branches:manage", "case_settings:manage",
                                    "case_triggers:manage",
                                    "imports:manage",
                                    "license_drafts:manage", "robots:manage"]


def test_only_admins_manage_robots() -> None:
    assert role_allows("admin", "robots", "manage")
    for role in ROLES:
        if role != "admin":
            assert not role_allows(role, "robots", "manage"), role


# --- Fixtures -------------------------------------------------------------------------


@pytest.fixture
def org(session: Session, branch: Branch) -> dict:
    """Region "central" holding RYD-001 (the `branch` fixture) and RYD-002; JED-014 outside."""
    central = Region(tenant_id=T, code="central", name="الوسطى")
    session.add(central)
    session.flush()
    branch.region_id = central.id
    ryd2 = Branch(tenant_id=T, company_id=branch.company_id, code="RYD-002", name="ب",
                  region_id=central.id)
    jed = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014", name="ج")
    session.add_all([ryd2, jed])
    ensure_roles(session, T)
    session.commit()
    return {"RYD-001": branch.id, "RYD-002": ryd2.id, "JED-014": jed.id}


def _user(session: Session, email: str = "u@deraah.test") -> User:
    user = create_user(session, T, email, None, audit.CLI)
    session.commit()
    return user


def _actions(session: Session) -> list[str]:
    return [a.action for a in session.query(AuditLog).order_by(AuditLog.id)]


# --- Scope ----------------------------------------------------------------------------


def test_region_grant_covers_the_region_branches_only(session: Session,
                                                      org: dict[str, int]) -> None:
    user = _user(session)
    grant_role(session, T, user.id, "regional_manager", "region", "central", audit.CLI)
    p = load_principal(session, user)
    assert p.branch_scope("assets", "read") == {org["RYD-001"], org["RYD-002"]}
    assert p.can("assets", "read", org["RYD-001"])
    assert not p.can("assets", "read", org["JED-014"])
    assert not p.can("assets", "read")                      # not tenant-wide
    assert not p.can_any("assets", "create")


def test_branch_grant_and_global_grant_combine(session: Session, org: dict[str, int]) -> None:
    user = _user(session)
    grant_role(session, T, user.id, "branch_officer", "branch", "JED-014", audit.CLI)
    p = load_principal(session, user)
    assert p.branch_scope("assets", "create") == {org["JED-014"]}
    grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    p = load_principal(session, user)
    assert p.branch_scope("assets", "read") is None         # viewer sees everything
    assert p.branch_scope("assets", "create") == {org["JED-014"]}  # but creates only there


def test_user_without_roles_can_do_nothing(session: Session, org: dict[str, int]) -> None:
    p = load_principal(session, _user(session))
    assert not p.can_any("branches", "read")
    assert p.branch_scope("branches", "read") == frozenset()
    assert p.permissions() == []


# --- Grants, revokes and audit --------------------------------------------------------


def test_grant_and_revoke_are_audited(session: Session, org: dict[str, int]) -> None:
    user = _user(session)
    actor = audit.Actor("admin@deraah.test", None)
    g = grant_role(session, T, user.id, "branch_officer", "branch", "RYD-001", actor)
    revoke_role(session, T, user.id, g.id, actor)
    session.commit()
    rows = session.query(AuditLog).order_by(AuditLog.id).all()
    assert [r.action for r in rows] == ["user.create", "user_role.grant", "user_role.revoke"]
    grant_row, revoke_row = rows[1], rows[2]
    assert grant_row.actor == "admin@deraah.test" and grant_row.tenant_id == T
    assert grant_row.after == {"id": g.id, "user_id": user.id, "role": "branch_officer",
                               "scope_type": "branch", "scope_code": "RYD-001",
                               "email": "u@deraah.test"}
    assert revoke_row.before == grant_row.after and revoke_row.after is None
    assert session.query(UserRole).count() == 0


@pytest.mark.parametrize("role,scope_type,code,kind", [
    ("nope", "global", None, "invalid"),
    ("viewer", "planet", None, "invalid"),
    ("viewer", "global", "RYD-001", "invalid"),
    ("viewer", "branch", None, "invalid"),
    ("viewer", "branch", "XXX-999", "not_found"),
    ("viewer", "region", "nowhere", "not_found"),
])
def test_invalid_grants_are_refused(session: Session, org: dict[str, int], role: str,
                                    scope_type: str, code: str | None, kind: str) -> None:
    user = _user(session)
    with pytest.raises(UserAdminError) as e:
        grant_role(session, T, user.id, role, scope_type, code, audit.CLI)
    assert e.value.kind == kind


def test_duplicate_grant_is_a_conflict(session: Session, org: dict[str, int]) -> None:
    user = _user(session)
    grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    with pytest.raises(UserAdminError) as e:
        grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    assert e.value.kind == "conflict"


def test_grants_cannot_reach_other_tenants(session: Session, org: dict[str, int]) -> None:
    from app.models import Tenant
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    stranger = create_user(session, "other", "x@other.test", None, audit.CLI)
    with pytest.raises(UserAdminError) as e:
        grant_role(session, T, stranger.id, "admin", "global", None, audit.CLI)
    assert e.value.kind == "not_found"


def test_last_global_admin_cannot_be_revoked(session: Session, org: dict[str, int]) -> None:
    a = _user(session, "a@deraah.test")
    ga = grant_role(session, T, a.id, "admin", "global", None, audit.CLI)
    with pytest.raises(UserAdminError) as e:
        revoke_role(session, T, a.id, ga.id, audit.CLI)
    assert e.value.kind == "conflict"
    b = _user(session, "b@deraah.test")
    grant_role(session, T, b.id, "admin", "global", None, audit.CLI)
    revoke_role(session, T, a.id, ga.id, audit.CLI)        # now allowed


def test_duplicate_email_is_a_conflict(session: Session, org: dict[str, int]) -> None:
    _user(session, "Dup@Deraah.test")
    with pytest.raises(UserAdminError) as e:
        create_user(session, T, "dup@deraah.test ", None, audit.CLI)
    assert e.value.kind == "conflict"


# --- create-admin ---------------------------------------------------------------------


def test_create_admin_is_idempotent(session: Session) -> None:
    user, granted = create_admin(session, "Boss@Deraah.test")
    assert granted and user.email == "boss@deraah.test"
    assert session.query(Role).filter_by(tenant_id=T).count() == len(ROLES)
    _, again = create_admin(session, "boss@deraah.test")
    assert not again
    assert _actions(session) == ["user.create", "user_role.grant"]
    assert all(a.actor == "cli" for a in session.query(AuditLog))


def test_cli_create_admin(monkeypatch: pytest.MonkeyPatch, session_factory: sessionmaker,
                          session: Session) -> None:
    import cli
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    monkeypatch.setattr(cli, "init_db", lambda: None)
    first = CliRunner().invoke(cli.cli, ["create-admin", "boss@deraah.test"])
    assert first.exit_code == 0 and "مدير النظام" in first.output
    second = CliRunner().invoke(cli.cli, ["create-admin", "boss@deraah.test"])
    assert second.exit_code == 0 and "بالفعل" in second.output
    p = load_principal(session, session.query(User).filter_by(email="boss@deraah.test").one())
    assert p.can("users", "manage")


# --- First login (JIT) ----------------------------------------------------------------

CLAIMS = {"sub": "kc-9", "email": "New@Deraah.test", "email_verified": True, "name": "جديد"}


def test_first_login_creates_user_without_roles(session: Session) -> None:
    user = sync_login(session, T, CLAIMS)
    assert (user.email, user.keycloak_sub, user.display_name) == ("new@deraah.test", "kc-9", "جديد")
    assert user.roles == []
    assert _actions(session) == ["user.first_login"]
    assert sync_login(session, T, CLAIMS).id == user.id     # found by sub next time


def test_first_login_links_a_preregistered_user(session: Session, org: dict[str, int]) -> None:
    pre = _user(session, "new@deraah.test")
    grant_role(session, T, pre.id, "viewer", "global", None, audit.CLI)
    user = sync_login(session, T, CLAIMS)
    assert user.id == pre.id and user.keycloak_sub == "kc-9"
    assert "user.link" in _actions(session)


def test_unverified_email_is_never_linked(session: Session) -> None:
    _user(session, "new@deraah.test")
    with pytest.raises(IdentityError):
        sync_login(session, T, {**CLAIMS, "email_verified": False})


def test_email_already_linked_to_another_identity_is_refused(session: Session) -> None:
    sync_login(session, T, CLAIMS)
    with pytest.raises(IdentityError):
        sync_login(session, T, {**CLAIMS, "sub": "kc-attacker"})


def test_identity_of_another_tenant_is_refused(session: Session) -> None:
    from app.models import Tenant
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    sync_login(session, "other", CLAIMS)
    with pytest.raises(IdentityError):
        sync_login(session, T, CLAIMS)


def test_roles_in_the_token_are_ignored(session: Session) -> None:
    claims = {**CLAIMS, "realm_access": {"roles": ["admin"]}, "roles": ["admin"]}
    user = sync_login(session, T, claims)
    assert load_principal(session, user).grants == ()


def test_last_login_is_touched_at_most_every_few_minutes(session: Session) -> None:
    t0 = datetime(2026, 12, 6, 9, 0)
    user = sync_login(session, T, CLAIMS, now=t0)
    sync_login(session, T, CLAIMS, now=t0 + timedelta(minutes=1))
    assert user.last_login_at == t0
    sync_login(session, T, CLAIMS, now=t0 + timedelta(minutes=10))
    assert user.last_login_at == t0 + timedelta(minutes=10)


def test_grant_to_a_missing_branch_gives_nothing(session: Session, org: dict[str, int]) -> None:
    """A grant whose branch disappeared fails closed instead of breaking every request."""
    user = _user(session)
    g = grant_role(session, T, user.id, "branch_officer", "branch", "JED-014", audit.CLI)
    grant_role(session, T, user.id, "viewer", "region", "central", audit.CLI)
    session.commit()
    session.query(UserRole).filter_by(id=g.id).update({"scope_id": 99999})
    session.commit()
    p = load_principal(session, user)
    assert [x.role for x in p.grants] == ["viewer"]
    assert not p.can_any("assets", "create")


def test_branch_grant_shows_its_region(session: Session, org: dict[str, int]) -> None:
    user = _user(session)
    grant_role(session, T, user.id, "viewer", "branch", "RYD-002", audit.CLI)
    p = load_principal(session, user)
    central = session.query(Region).filter_by(code="central").one()
    assert p.region_scope("regions", "read") == {central.id}


def test_revoking_an_inactive_admin_is_allowed(session: Session, org: dict[str, int]) -> None:
    active = _user(session, "a@deraah.test")
    grant_role(session, T, active.id, "admin", "global", None, audit.CLI)
    gone = _user(session, "gone@deraah.test")
    g = grant_role(session, T, gone.id, "admin", "global", None, audit.CLI)
    gone.is_active = False
    session.commit()
    revoke_role(session, T, gone.id, g.id, audit.CLI)       # the active admin remains


def test_only_active_admin_cannot_drop_admin_even_if_inactive_admins_exist(
        session: Session, org: dict[str, int]) -> None:
    active = _user(session, "a@deraah.test")
    ga = grant_role(session, T, active.id, "admin", "global", None, audit.CLI)
    gone = _user(session, "gone@deraah.test")
    grant_role(session, T, gone.id, "admin", "global", None, audit.CLI)
    gone.is_active = False
    session.commit()
    with pytest.raises(UserAdminError):
        revoke_role(session, T, active.id, ga.id, audit.CLI)


# --- Parallel first requests ----------------------------------------------------------


def _miss_once(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """The first call of each named lookup misses, as if a parallel request had not
    committed yet when this request looked."""
    import app.services.users as users_mod
    for name in names:
        real = getattr(users_mod, name)
        calls = {"n": 0}

        def fake(*args: object, _real: Callable[..., object] = real,
                 _calls: dict[str, int] = calls) -> object:
            _calls["n"] += 1
            return None if _calls["n"] == 1 else _real(*args)

        monkeypatch.setattr(users_mod, name, fake)


def test_parallel_first_login_recovers_from_the_unique_index(
        session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    winner = sync_login(session, T, CLAIMS)          # the other request, already committed
    session.commit()
    # Both lookups miss, so this request INSERTs and hits uq_users_keycloak_sub: the savepoint
    # rolls back and the winner's row is re-read instead of failing with a 500.
    _miss_once(monkeypatch, "_find_by_sub", "_find_by_email")
    user = sync_login(session, T, CLAIMS)
    session.commit()
    assert user.id == winner.id
    assert session.query(User).count() == 1
    assert _actions(session) == ["user.first_login"]


def test_parallel_link_writes_one_audit_row(session: Session, org: dict[str, int],
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    pre = _user(session, "new@deraah.test")
    sync_login(session, T, CLAIMS)                   # the other request linked it
    session.commit()
    _miss_once(monkeypatch, "_find_by_sub")
    user = sync_login(session, T, CLAIMS)
    assert user.id == pre.id
    assert _actions(session).count("user.link") == 1


def test_parallel_identical_grant_is_a_conflict(session: Session, org: dict[str, int],
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """The pre-check misses a grant a parallel request just committed: the unique index
    catches it and the admin gets a 409, with no second grant or audit row."""
    import app.services.users as users_mod
    user = _user(session)
    grant_role(session, T, user.id, "branch_officer", "branch", "RYD-001", audit.CLI)
    grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    session.commit()
    monkeypatch.setattr(users_mod, "_has_grant", lambda *a: False)
    for args in (("branch_officer", "branch", "RYD-001"), ("viewer", "global", None)):
        with pytest.raises(UserAdminError) as e:
            grant_role(session, T, user.id, *args, audit.CLI)
        assert e.value.kind == "conflict"
    session.commit()                                 # the session is still usable
    assert session.query(UserRole).count() == 2
    assert _actions(session).count("user_role.grant") == 2


def test_load_principal_uses_a_fixed_number_of_queries(session: Session,
                                                       org: dict[str, int]) -> None:
    from sqlalchemy import event
    user = _user(session)
    grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    grant_role(session, T, user.id, "regional_manager", "region", "central", audit.CLI)
    for code in ("RYD-001", "RYD-002", "JED-014"):
        grant_role(session, T, user.id, "branch_officer", "branch", code, audit.CLI)
    session.commit()
    session.refresh(user)                            # not part of what we measure
    statements: list[str] = []
    bind = session.get_bind()

    def listener(*a: object) -> None:
        statements.append(str(a[2]))       # (conn, cursor, statement, ...)

    event.listen(bind, "before_cursor_execute", listener)
    try:
        p = load_principal(session, user)
    finally:
        event.remove(bind, "before_cursor_execute", listener)
    assert len(p.grants) == 5
    assert len(statements) <= 4, statements


def test_non_duplicate_integrity_errors_are_not_reported_as_duplicates(
        session: Session, org: dict[str, int], monkeypatch: pytest.MonkeyPatch) -> None:
    """A CHECK/FK failure must surface as an error, not as "already granted"."""
    from sqlalchemy.exc import IntegrityError

    import app.services.users as users_mod
    user = _user(session)
    monkeypatch.setattr(users_mod, "_resolve_scope", lambda *a: None)   # branch w/o scope_id
    with pytest.raises(IntegrityError):
        grant_role(session, T, user.id, "viewer", "branch", "RYD-001", audit.CLI)


def test_revoking_a_non_admin_grant_takes_no_admin_lock(
        session: Session, org: dict[str, int], monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.users as users_mod
    calls: list[str] = []
    monkeypatch.setattr(users_mod, "_lock_global_admin_grants",
                        lambda *a: calls.append("lock"))
    user = _user(session)
    g = grant_role(session, T, user.id, "viewer", "global", None, audit.CLI)
    revoke_role(session, T, user.id, g.id, audit.CLI)
    assert calls == []


def test_an_admin_can_drop_a_duplicate_copy_of_their_own_admin_grant(
        session: Session, org: dict[str, int]) -> None:
    """Pre-0006 races could leave the only admin with two global admin grants; migration 0006
    asks for the extra one to be revoked, so that revoke must succeed — but not the last one."""
    user = _user(session)
    first = grant_role(session, T, user.id, "admin", "global", None, audit.CLI)
    role = session.query(Role).filter_by(tenant_id=T, key="admin").one()
    session.execute(text("DROP INDEX uq_user_roles_global"))   # a pre-0006 database
    extra = UserRole(tenant_id=T, user_id=user.id, role_id=role.id, scope_type="global")
    session.add(extra)
    session.flush()
    revoke_role(session, T, user.id, extra.id, audit.CLI)
    with pytest.raises(UserAdminError) as e:
        revoke_role(session, T, user.id, first.id, audit.CLI)
    assert e.value.kind == "conflict"


def test_every_seeded_demo_user_can_log_in_to_the_dev_realm() -> None:
    """A seeded user missing from the Keycloak import cannot log in (robot operator, P2.2)."""
    import json
    from pathlib import Path

    from app.services.seed import DEMO_USERS

    realm = json.loads((Path(__file__).resolve().parents[1] / "infra" / "keycloak" / "import"
                        / "deraah-realm.json").read_text(encoding="utf-8"))
    verified = {u["email"] for u in realm["users"] if u.get("emailVerified") and u["enabled"]}
    assert {email for email, *_ in DEMO_USERS} <= verified
