"""legacy renewal jobs: move renewal_jobs to legacy_renewal_jobs (never deleted)

Revision ID: 0004_legacy_renewal_jobs
Revises: 0003_regions_assets
Create Date: 2026-12-05

The MVP UiPath queue is kept as history once Cases replace it (P2). Adds
new_expiry_date (filled when a job is done). Status values are free text in the column;
the allowed set, including cancelled and escalated, is LEGACY_JOB_STATUSES in code.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_legacy_renewal_jobs"
down_revision: str | None = "0003_regions_assets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("renewal_jobs") as batch:
        batch.drop_index("ix_renewal_jobs_tenant_id")
        batch.drop_constraint("fk_renewal_jobs_tenant_id_tenants", type_="foreignkey")
    op.rename_table("renewal_jobs", "legacy_renewal_jobs")
    with op.batch_alter_table("legacy_renewal_jobs") as batch:
        batch.add_column(sa.Column("new_expiry_date", sa.Date(), nullable=True))
        batch.create_foreign_key("fk_legacy_renewal_jobs_tenant_id_tenants", "tenants",
                                 ["tenant_id"], ["id"])
        batch.create_index("ix_legacy_renewal_jobs_tenant_id", ["tenant_id"])


def downgrade() -> None:
    with op.batch_alter_table("legacy_renewal_jobs") as batch:
        batch.drop_index("ix_legacy_renewal_jobs_tenant_id")
        batch.drop_constraint("fk_legacy_renewal_jobs_tenant_id_tenants", type_="foreignkey")
        batch.drop_column("new_expiry_date")
    op.rename_table("legacy_renewal_jobs", "renewal_jobs")
    with op.batch_alter_table("renewal_jobs") as batch:
        batch.create_foreign_key("fk_renewal_jobs_tenant_id_tenants", "tenants",
                                 ["tenant_id"], ["id"])
        batch.create_index("ix_renewal_jobs_tenant_id", ["tenant_id"])
