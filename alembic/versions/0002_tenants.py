"""tenants: add the tenants table and a required tenant_id on every table

Revision ID: 0002_tenants
Revises: 0001_baseline
Create Date: 2026-12-05

Existing rows are assigned to the single tenant "deraah".
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_tenants"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_ID = "deraah"
SCOPED_TABLES: tuple[str, ...] = ("companies", "branches", "licenses", "alerts", "renewal_jobs")


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.execute(sa.text("INSERT INTO tenants (id, name, created_at) "
                       "VALUES (:id, 'Deraah', CURRENT_TIMESTAMP)").bindparams(id=TENANT_ID))

    for table in SCOPED_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("tenant_id", sa.String(64), nullable=True))
        # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text - `table` comes from the constant SCOPED_TABLES, the value is a bind
        op.execute(sa.text(f"UPDATE {table} SET tenant_id = :t").bindparams(t=TENANT_ID))
        with op.batch_alter_table(table) as batch:
            batch.alter_column("tenant_id", existing_type=sa.String(64), nullable=False)
            batch.create_foreign_key(f"fk_{table}_tenant_id_tenants", "tenants",
                                     ["tenant_id"], ["id"])
            batch.create_index(f"ix_{table}_tenant_id", ["tenant_id"])


def downgrade() -> None:
    for table in reversed(SCOPED_TABLES):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_tenant_id")
            batch.drop_constraint(f"fk_{table}_tenant_id_tenants", type_="foreignkey")
            batch.drop_column("tenant_id")
    op.drop_table("tenants")
