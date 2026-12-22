"""case_settings: the renewal template version a tenant's new cases use (renewal v4 §a)

Revision ID: 0027_case_settings
Revises: 0026_batch_claim_client
Create Date: 2026-12-21

One row per (tenant, template kind); no row = the adapter's default version (v3). Downgrade
drops the table: every tenant goes back to the default for new cases (open v4 cases keep
their template row and run on).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_case_settings"
down_revision: str | None = "0026_batch_claim_client"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "case_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("template_kind", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_case_settings_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"],
                                name=op.f("fk_case_settings_updated_by_users")),
        sa.UniqueConstraint("tenant_id", "template_kind",
                            name="uq_case_settings_tenant_id_template_kind"),
    )
    op.create_index(op.f("ix_case_settings_tenant_id"), "case_settings", ["tenant_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_case_settings_tenant_id"), table_name="case_settings")
    op.drop_table("case_settings")
