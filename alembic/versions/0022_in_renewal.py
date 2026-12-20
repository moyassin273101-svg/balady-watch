"""in_renewal: the status a Balady license takes when its renewal is submitted

Revision ID: 0022_in_renewal
Revises: 0021_branch_management
Create Date: 2026-12-19

- assets.status_before_renewal: the status the license had when the system set it to
  `in_renewal` (app/services/renewal_status.py); it comes back when the renewal case is
  cancelled. `in_renewal` itself is a value of the existing `status` column, which has no
  check constraint (adding one is in docs/REVIEW_BACKLOG.md).
- assets.expiry_update_due_at: a renewal closed without a readable new expiry; no new
  renewal case until the expiry is updated (app/services/expiry_missing.py).

Downgrade refuses while a license is `in_renewal`: the older code does not know the status
and could not bring the previous one back.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_in_renewal"
down_revision: str | None = "0021_branch_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("assets") as batch:
        batch.add_column(sa.Column("status_before_renewal", sa.String(16), nullable=True))
        batch.add_column(sa.Column("expiry_update_due_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    assets = sa.table("assets", sa.column("status", sa.String()))
    found = op.get_bind().execute(sa.select(sa.func.count()).select_from(assets)
                                  .where(assets.c.status == "in_renewal")).scalar()
    if found:
        raise RuntimeError(f"cannot downgrade: {found} asset(s) are in_renewal; finish or "
                           "cancel their renewal cases first")
    with op.batch_alter_table("assets") as batch:
        batch.drop_column("expiry_update_due_at")
        batch.drop_column("status_before_renewal")
