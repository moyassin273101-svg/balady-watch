"""branch management: deactivate instead of delete; branch Excel imports

Revision ID: 0021_branch_management
Revises: 0020_case_triggers
Create Date: 2026-12-15

- branches.is_active (existing rows: true). A branch is never deleted.
- license_imports.kind: 'licenses' (existing rows) or 'branches'. The branch import reuses
  the preview -> commit storage and the cleanup of the license import.

Downgrade refuses while a branch is inactive or a branch import exists: dropping the
columns would silently reactivate the branch or turn the import into a license import.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_branch_management"
down_revision: str | None = "0020_case_triggers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("branches") as batch:
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False,
                                   server_default=sa.true()))
    with op.batch_alter_table("license_imports") as batch:
        batch.add_column(sa.Column("kind", sa.String(16), nullable=False,
                                   server_default="licenses"))
        batch.create_check_constraint(op.f("ck_license_imports_kind"),
                                      "kind IN ('licenses', 'branches')")


def downgrade() -> None:
    bind = op.get_bind()
    branches = sa.table("branches", sa.column("is_active", sa.Boolean()))
    imports = sa.table("license_imports", sa.column("kind", sa.String()))
    inactive = bind.execute(sa.select(sa.func.count()).select_from(branches)
                            .where(branches.c.is_active.is_(False))).scalar()
    branch_imports = bind.execute(sa.select(sa.func.count()).select_from(imports)
                                  .where(imports.c.kind == "branches")).scalar()
    if inactive or branch_imports:
        raise RuntimeError(
            f"cannot downgrade: {inactive} inactive branch(es) and {branch_imports} branch "
            "import(s) exist; reactivate or remove them first")
    with op.batch_alter_table("license_imports") as batch:
        batch.drop_constraint(op.f("ck_license_imports_kind"), type_="check")
        batch.drop_column("kind")
    with op.batch_alter_table("branches") as batch:
        batch.drop_column("is_active")
