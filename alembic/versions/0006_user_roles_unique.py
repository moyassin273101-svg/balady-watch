"""user_roles: one grant per (user, role, scope)

Revision ID: 0006_user_roles_unique
Revises: 0005_users_roles_audit
Create Date: 2026-12-06

Two partial unique indexes (global grants have scope_id NULL, which a plain UNIQUE would never
compare). Existing duplicates stop the upgrade with a clear message instead of being deleted
silently (grants are only removed through the audited revoke).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.migrations import SchemaStateError

revision: str = "0006_user_roles_unique"
down_revision: str | None = "0005_users_roles_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GLOBAL_WHERE = "scope_id IS NULL"
SCOPED_WHERE = "scope_id IS NOT NULL"


def upgrade() -> None:
    # Extra copies = every row of a duplicate group except the oldest one.
    extra = op.get_bind().execute(sa.text(
        "SELECT r.id, r.user_id FROM user_roles r WHERE EXISTS ("
        " SELECT 1 FROM user_roles o WHERE o.tenant_id = r.tenant_id"
        " AND o.user_id = r.user_id AND o.role_id = r.role_id"
        " AND o.scope_type = r.scope_type"
        " AND (o.scope_id = r.scope_id OR (o.scope_id IS NULL AND r.scope_id IS NULL))"
        " AND o.id < r.id) ORDER BY r.id"
    )).all()
    if extra:
        rows = "، ".join(f"user {e.user_id} / grant {e.id}" for e in extra)
        # The API runs this migration at startup, so the revoke must happen on the release
        # that is still running (DELETE /admin/users/{user}/roles/{grant}, audited).
        raise SchemaStateError(
            "فيه صلاحيات مكررة لازم تتسحب قبل الترقية، من النسخة الحالية "
            f"(DELETE /admin/users/<user>/roles/<grant>): {rows}")
    op.create_index(op.f("uq_user_roles_global"), "user_roles",
                    ["tenant_id", "user_id", "role_id"], unique=True,
                    sqlite_where=sa.text(GLOBAL_WHERE), postgresql_where=sa.text(GLOBAL_WHERE))
    op.create_index(op.f("uq_user_roles_scoped"), "user_roles",
                    ["tenant_id", "user_id", "role_id", "scope_type", "scope_id"], unique=True,
                    sqlite_where=sa.text(SCOPED_WHERE), postgresql_where=sa.text(SCOPED_WHERE))


def downgrade() -> None:
    op.drop_index(op.f("uq_user_roles_scoped"), table_name="user_roles")
    op.drop_index(op.f("uq_user_roles_global"), table_name="user_roles")
