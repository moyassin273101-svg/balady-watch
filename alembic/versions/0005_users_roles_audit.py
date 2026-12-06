"""users, roles, user_roles and an append-only audit_log

Revision ID: 0005_users_roles_audit
Revises: 0004_legacy_renewal_jobs
Create Date: 2026-12-06

Keycloak is identity only; roles and their scope live here (DESIGN.md §7). Every existing
tenant gets the eight roles of DESIGN.md §4. audit_log rejects UPDATE/DELETE (and TRUNCATE on
Postgres) with database triggers (DESIGN.md §10). Names are spelled out with op.f() so this
migration does not depend on the live naming convention.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_users_roles_audit"
down_revision: str | None = "0004_legacy_renewal_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy of app.authz.ROLES at this revision.
ROLES: list[tuple[str, str]] = [
    ("admin", "مدير النظام"),
    ("licensing_manager", "مدير التراخيص"),
    ("regional_manager", "مدير منطقة"),
    ("finance_approver", "معتمد مالي"),
    ("accountant", "محاسب"),
    ("branch_officer", "مسؤول فرع"),
    ("procurement", "المشتريات"),
    ("viewer", "مشاهد"),
]

APPEND_ONLY_MSG = "audit_log is append-only"


def _tenant_fk(table: str) -> sa.Column:
    return sa.Column("tenant_id", sa.String(64),
                     sa.ForeignKey("tenants.id", name=op.f(f"fk_{table}_tenant_id_tenants")),
                     nullable=False)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant_fk("users"),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(), nullable=True),
        sa.Column("keycloak_sub", sa.String(64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("tenant_id", "email", name=op.f("uq_users_tenant_id_email")),
        sa.UniqueConstraint("keycloak_sub", name=op.f("uq_users_keycloak_sub")),
    )
    op.create_index(op.f("ix_users_tenant_id"), "users", ["tenant_id"])

    roles = op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant_fk("roles"),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("tenant_id", "key", name=op.f("uq_roles_tenant_id_key")),
    )
    op.create_index(op.f("ix_roles_tenant_id"), "roles", ["tenant_id"])

    op.create_table(
        "user_roles",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant_fk("user_roles"),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("scope_type", sa.String(16), nullable=False),
        sa.Column("scope_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_roles")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                name=op.f("fk_user_roles_user_id_users")),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"],
                                name=op.f("fk_user_roles_role_id_roles")),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],
                                name=op.f("fk_user_roles_created_by_users")),
        sa.CheckConstraint("scope_type IN ('global', 'region', 'branch')",
                           name=op.f("ck_user_roles_scope_type")),
        sa.CheckConstraint("(scope_type = 'global') = (scope_id IS NULL)",
                           name=op.f("ck_user_roles_scope_id")),
    )
    op.create_index(op.f("ix_user_roles_tenant_id"), "user_roles", ["tenant_id"])
    op.create_index(op.f("ix_user_roles_user_id"), "user_roles", ["user_id"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        _tenant_fk("audit_log"),
        sa.Column("actor", sa.String(320), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=True),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"],
                                name=op.f("fk_audit_log_actor_user_id_users")),
    )
    op.create_index(op.f("ix_audit_log_tenant_id"), "audit_log", ["tenant_id"])
    op.create_index(op.f("ix_audit_log_at"), "audit_log", ["at"])

    tenants = [row[0] for row in op.get_bind().execute(sa.text("SELECT id FROM tenants"))]
    op.bulk_insert(roles, [{"tenant_id": t, "key": k, "name": n}
                           for t in tenants for k, n in ROLES])

    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"""
            CREATE OR REPLACE FUNCTION audit_log_append_only() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION '{APPEND_ONLY_MSG}'; END $$""")
        op.execute("CREATE TRIGGER audit_log_no_change BEFORE UPDATE OR DELETE ON audit_log "
                   "FOR EACH ROW EXECUTE FUNCTION audit_log_append_only()")
        op.execute("CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log "
                   "FOR EACH STATEMENT EXECUTE FUNCTION audit_log_append_only()")
    else:
        for event in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER audit_log_no_{event.lower()} BEFORE {event} "
                       f"ON audit_log BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_MSG}'); END")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_truncate ON audit_log")
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_change ON audit_log")
        op.execute("DROP FUNCTION IF EXISTS audit_log_append_only()")
    else:
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_update")
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_delete")
    op.drop_index(op.f("ix_audit_log_at"), table_name="audit_log")
    op.drop_index(op.f("ix_audit_log_tenant_id"), table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index(op.f("ix_user_roles_user_id"), table_name="user_roles")
    op.drop_index(op.f("ix_user_roles_tenant_id"), table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index(op.f("ix_roles_tenant_id"), table_name="roles")
    op.drop_table("roles")
    op.drop_index(op.f("ix_users_tenant_id"), table_name="users")
    op.drop_table("users")
