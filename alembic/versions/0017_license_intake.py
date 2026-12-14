"""license intake: asset versions, license drafts, a license's own documents

Revision ID: 0017_license_intake
Revises: 0016_audit_outcome_request_id
Create Date: 2026-12-13

- assets.superseded_by_id / superseded_at: a newer license of the same branch and kind
  archives the old row (never deleted). assets.status_reason: why a license was suspended
  or cancelled. The statuses `suspended` and `cancelled` are values of the existing
  `status` column (no constraint on it), so they need no schema change.
- license_drafts: an uploaded certificate waiting for review (POST /licenses/extract).
- documents.asset_id, and case_id becomes optional: a license's certificate belongs to the
  asset, not to a case. A row has a case or an asset (check constraint).

Downgrade: rows that exist only because of this revision cannot be kept by the older
schema. Documents without a case are refused (move or export them first) instead of being
dropped silently; the drafts table and the version columns are dropped.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_license_intake"
down_revision: str | None = "0016_audit_outcome_request_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("assets") as batch:
        batch.add_column(sa.Column("superseded_by_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("superseded_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("status_reason", sa.Text(), nullable=True))
        batch.create_foreign_key(op.f("fk_assets_superseded_by_id_assets"), "assets",
                                 ["superseded_by_id"], ["id"])
        batch.create_index(op.f("ix_assets_superseded_by_id"), ["superseded_by_id"])
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("asset_id", sa.Integer(), nullable=True))
        batch.alter_column("case_id", existing_type=sa.Integer(), nullable=True)
        batch.create_foreign_key(op.f("fk_documents_asset_id_assets"), "assets",
                                 ["asset_id"], ["id"])
        batch.create_index(op.f("ix_documents_asset_id"), ["asset_id"])
        batch.create_check_constraint(op.f("ck_documents_owner"),
                                      "case_id IS NOT NULL OR asset_id IS NOT NULL")
    op.create_table(
        "license_drafts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("s3_key", sa.String(512), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("extracted", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_license_drafts"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name="fk_license_drafts_tenant_id_tenants"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],
                                name="fk_license_drafts_created_by_users"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"],
                                name="fk_license_drafts_branch_id_branches"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"],
                                name="fk_license_drafts_asset_id_assets"),
    )
    op.create_index("ix_license_drafts_tenant_id", "license_drafts", ["tenant_id"])
    op.create_index("ix_license_drafts_tenant_id_created_by", "license_drafts",
                    ["tenant_id", "created_by"])


def downgrade() -> None:
    bind = op.get_bind()
    orphans = bind.execute(sa.text(
        "SELECT count(*) FROM documents WHERE case_id IS NULL")).scalar() or 0
    if orphans:
        raise RuntimeError(
            f"{orphans} document(s) belong to a license and not to a case: the older "
            "schema cannot hold them. Export or re-attach them before downgrading.")
    op.drop_index("ix_license_drafts_tenant_id_created_by", table_name="license_drafts")
    op.drop_index("ix_license_drafts_tenant_id", table_name="license_drafts")
    op.drop_table("license_drafts")
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint(op.f("ck_documents_owner"), type_="check")
        batch.drop_index(op.f("ix_documents_asset_id"))
        batch.drop_constraint(op.f("fk_documents_asset_id_assets"), type_="foreignkey")
        batch.alter_column("case_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("asset_id")
    with op.batch_alter_table("assets") as batch:
        batch.drop_index(op.f("ix_assets_superseded_by_id"))
        batch.drop_constraint(op.f("fk_assets_superseded_by_id_assets"), type_="foreignkey")
        batch.drop_column("status_reason")
        batch.drop_column("superseded_at")
        batch.drop_column("superseded_by_id")
