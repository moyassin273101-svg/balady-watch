"""regions and assets: add regions + branches.region_id, rename licenses to assets

Revision ID: 0003_regions_assets
Revises: 0002_tenants
Create Date: 2026-12-05

- regions (per tenant) and an optional branches.region_id; branch codes unique per tenant
- licenses -> assets, licenses.type -> assets.kind (rows kept; License stays a code alias)
- alerts.license_id -> alerts.asset_id
- Postgres: constraints/sequences named after the old table are renamed to the naming
  convention (pk_assets, ...) so later migrations can address them by convention name.
  SQLite keeps old names; batch mode rebuilds its tables whenever they matter.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.migrations import SchemaStateError

revision: str = "0003_regions_assets"
down_revision: str | None = "0002_tenants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, old name, new name) for Postgres constraint renames, and sequence renames.
PG_CONSTRAINTS: list[tuple[str, str, str]] = [
    ("assets", "pk_licenses", "pk_assets"),
    ("assets", "fk_licenses_branch_id_branches", "fk_assets_branch_id_branches"),
    ("alerts", "fk_alerts_license_id_licenses", "fk_alerts_asset_id_assets"),
]
PG_SEQUENCES: list[tuple[str, str]] = [("licenses_id_seq", "assets_id_seq")]


def _rename_pg_objects(reverse: bool) -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, old, new in PG_CONSTRAINTS:
        if reverse:
            table = "licenses" if table == "assets" else table
            old, new = new, old
        op.execute(f'ALTER TABLE {table} RENAME CONSTRAINT "{old}" TO "{new}"')
    for old, new in PG_SEQUENCES:
        if reverse:
            old, new = new, old
        op.execute(f'ALTER SEQUENCE "{old}" RENAME TO "{new}"')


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

    # The MVP never enforced unique branch codes: fail with a clear message, not a raw
    # constraint error halfway through the upgrade.
    dupes = op.get_bind().execute(sa.text(
        "SELECT tenant_id, code FROM branches GROUP BY tenant_id, code HAVING COUNT(*) > 1"
    )).all()
    if dupes:
        codes = "، ".join(sorted(code for _, code in dupes))
        raise SchemaStateError(f"أكواد فروع مكررة لازم تتصلّح قبل الترقية: {codes}")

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

    _rename_pg_objects(reverse=False)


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
    _rename_pg_objects(reverse=True)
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
