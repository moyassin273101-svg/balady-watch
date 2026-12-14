"""license_imports: an Excel import waiting for its commit

Revision ID: 0018_license_imports
Revises: 0017_license_intake
Create Date: 2026-12-13

POST /imports/licenses parses the sheet and stores the parsed rows with the preview; POST
/imports/{id}/commit writes them. Downgrade drops the table: it holds previews and commit
counts only (what an import changed is in assets and audit_log).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_license_imports"
down_revision: str | None = "0017_license_intake"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "license_imports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("committed_at", sa.DateTime(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_license_imports"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name="fk_license_imports_tenant_id_tenants"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],
                                name="fk_license_imports_created_by_users"),
    )
    op.create_index("ix_license_imports_tenant_id", "license_imports", ["tenant_id"])
    op.create_index("ix_license_imports_tenant_id_created_by", "license_imports",
                    ["tenant_id", "created_by"])


def downgrade() -> None:
    op.drop_index("ix_license_imports_tenant_id_created_by", table_name="license_imports")
    op.drop_index("ix_license_imports_tenant_id", table_name="license_imports")
    op.drop_table("license_imports")
