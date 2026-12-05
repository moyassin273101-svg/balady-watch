"""regions and assets: add regions + branches.region_id, rename licenses to assets

Revision ID: 0003_regions_assets
Revises: 0002_tenants
Create Date: 2026-12-05

- regions (per tenant) and an optional branches.region_id; branch codes unique per tenant
- licenses -> assets, licenses.type -> assets.kind (rows kept; License stays a code alias)
- alerts.license_id -> alerts.asset_id
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_regions_assets"
down_revision: str | None = "0002_tenants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "regions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey(
            "tenants.id", name="fk_regions_tenant_id_tenants"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.UniqueConstraint("tenant_id", "code", name="uq_regions_tenant_id_code"),
    )
    op.create_index("ix_regions_tenant_id", "regions", ["tenant_id"])

    with op.batch_alter_table("branches") as batch:
        batch.add_column(sa.Column("region_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_branches_region_id_regions", "regions",
                                 ["region_id"], ["id"])
        batch.create_unique_constraint("uq_branches_tenant_id_code", ["tenant_id", "code"])

    # licenses -> assets: drop the tenant FK/index named after the old table, rename, and
    # recreate them under the new name.
    with op.batch_alter_table("licenses") as batch:
        batch.drop_index("ix_licenses_tenant_id")
        batch.drop_constraint("fk_licenses_tenant_id_tenants", type_="foreignkey")
    op.rename_table("licenses", "assets")
    with op.batch_alter_table("assets") as batch:
        batch.alter_column("type", new_column_name="kind",
                           existing_type=sa.String(), existing_nullable=False)
        batch.create_foreign_key("fk_assets_tenant_id_tenants", "tenants", ["tenant_id"], ["id"])
        batch.create_index("ix_assets_tenant_id", ["tenant_id"])

    with op.batch_alter_table("alerts") as batch:
        batch.alter_column("license_id", new_column_name="asset_id",
                           existing_type=sa.Integer(), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("alerts") as batch:
        batch.alter_column("asset_id", new_column_name="license_id",
                           existing_type=sa.Integer(), existing_nullable=False)

    with op.batch_alter_table("assets") as batch:
        batch.drop_index("ix_assets_tenant_id")
        batch.drop_constraint("fk_assets_tenant_id_tenants", type_="foreignkey")
        batch.alter_column("kind", new_column_name="type",
                           existing_type=sa.String(), existing_nullable=False)
    op.rename_table("assets", "licenses")
    with op.batch_alter_table("licenses") as batch:
        batch.create_foreign_key("fk_licenses_tenant_id_tenants", "tenants",
                                 ["tenant_id"], ["id"])
        batch.create_index("ix_licenses_tenant_id", ["tenant_id"])

    with op.batch_alter_table("branches") as batch:
        batch.drop_constraint("uq_branches_tenant_id_code", type_="unique")
        batch.drop_constraint("fk_branches_region_id_regions", type_="foreignkey")
        batch.drop_column("region_id")

    op.drop_index("ix_regions_tenant_id", table_name="regions")
    op.drop_table("regions")
