"""Concurrency guarantees that only a real Postgres can show (integration)."""
import threading
import time

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.migrations import upgrade_to_head
from app.models import Role, UserRole
from app.services import audit
from app.services.users import UserAdminError, create_user, grant_role, revoke_role
from app.tenancy import DEFAULT_TENANT_ID as T

pytestmark = pytest.mark.integration


def test_two_admins_revoking_each_other_leave_one_admin(pg_engine: Engine) -> None:
    """Without the row lock both revokes would see the other admin and succeed, leaving the
    tenant with none. With it, the second waits for the first, recounts, and is refused."""
    upgrade_to_head(pg_engine)
    with Session(pg_engine) as s:
        a = create_user(s, T, "a@deraah.test", None, audit.CLI)
        b = create_user(s, T, "b@deraah.test", None, audit.CLI)
        ga = grant_role(s, T, a.id, "admin", "global", None, audit.CLI)
        gb = grant_role(s, T, b.id, "admin", "global", None, audit.CLI)
        s.commit()
        a_id, b_id, ga_id, gb_id = a.id, b.id, ga.id, gb.id

    outcome: dict[str, object] = {}

    def second() -> None:
        with Session(pg_engine) as s:
            try:
                revoke_role(s, T, a_id, ga_id, audit.Actor("b@deraah.test", b_id))
                s.commit()
                outcome["result"] = "revoked"
            except UserAdminError as e:
                s.rollback()
                outcome["result"] = e.kind

    t = threading.Thread(target=second, daemon=True)
    with Session(pg_engine) as first:
        revoke_role(first, T, b_id, gb_id, audit.Actor("a@deraah.test", a_id))  # uncommitted
        t.start()
        try:
            time.sleep(1.0)
            waited = t.is_alive()
        finally:
            first.commit()                 # always release the lock, even if an assert fails
    t.join(timeout=30)
    assert waited, "the second revoke must wait for the first transaction's lock"
    assert not t.is_alive(), "the second revoke never finished"
    assert outcome["result"] == "conflict"
    with Session(pg_engine) as s:
        admins = (s.query(UserRole).join(Role, UserRole.role_id == Role.id)
                  .filter(Role.key == "admin", UserRole.scope_type == "global").all())
        assert [g.user_id for g in admins] == [a_id]


def test_unique_indexes_reject_duplicate_grants(pg_engine: Engine) -> None:
    from sqlalchemy.exc import IntegrityError

    upgrade_to_head(pg_engine)
    with Session(pg_engine) as s:
        user = create_user(s, T, "u@deraah.test", None, audit.CLI)
        role = s.query(Role).filter_by(tenant_id=T, key="viewer").one()
        s.commit()
        for _ in range(2):
            s.add(UserRole(tenant_id=T, user_id=user.id, role_id=role.id, scope_type="global"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_duplicate_grant_maps_to_conflict_on_postgres(pg_engine: Engine,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """Postgres names the violated index (diag.constraint_name): only ours means 409."""
    import app.services.users as users_mod

    upgrade_to_head(pg_engine)
    with Session(pg_engine) as s:
        user = create_user(s, T, "d@deraah.test", None, audit.CLI)
        grant_role(s, T, user.id, "viewer", "global", None, audit.CLI)
        s.commit()
        monkeypatch.setattr(users_mod, "_has_grant", lambda *a: False)
        with pytest.raises(UserAdminError) as e:
            grant_role(s, T, user.id, "viewer", "global", None, audit.CLI)
        assert e.value.kind == "conflict"
        s.commit()                     # the savepoint kept the transaction usable
