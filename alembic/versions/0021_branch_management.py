"""branch management: deactivate instead of delete; the master sheet import

Revision ID: 0021_branch_management
Revises: 0020_case_triggers
Create Date: 2026-12-15

- branches.is_active (existing rows: true). A branch is never deleted.
- branches.attributes (JSON) and assets.notes: the master sheet's descriptive columns.
- license_imports.kind: 'licenses' (existing rows) or 'master'. The master sheet import
  reuses the preview -> commit storage and the cleanup of the license import.

Downgrade refuses while data would be lost or changed silently: an inactive branch (it
would be active again), branch attributes or asset notes, or a master sheet import.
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
        batch.add_column(sa.Column("attributes", sa.JSON()))
    with op.batch_alter_table("assets") as batch:
        batch.add_column(sa.Column("notes", sa.Text()))
    with op.batch_alter_table("license_imports") as batch:
        batch.add_column(sa.Column("kind", sa.String(16), nullable=False,
                                   server_default="licenses"))
        batch.create_check_constraint(op.f("ck_license_imports_kind"),
                                      "kind IN ('licenses', 'master')")


def downgrade() -> None:
    bind = op.get_bind()
    branches = sa.table("branches", sa.column("is_active", sa.Boolean()),
                        sa.column("attributes", sa.JSON()))
    assets = sa.table("assets", sa.column("notes", sa.Text()))
    imports = sa.table("license_imports", sa.column("kind", sa.String()))
    found = {
        "inactive branch(es)": (branches, branches.c.is_active.is_(False)),
        "branch(es) with attributes": (branches, branches.c.attributes.is_not(None)),
        "asset(s) with notes": (assets, assets.c.notes.is_not(None)),
        "master sheet import(s)": (imports, imports.c.kind == "master"),
    }
    counts = {name: bind.execute(sa.select(sa.func.count()).select_from(table)
                                 .where(cond)).scalar()
              for name, (table, cond) in found.items()}
    if any(counts.values()):
        raise RuntimeError("cannot downgrade, data would be lost: " + ", ".join(
            f"{n} {name}" for name, n in counts.items() if n))
    with op.batch_alter_table("license_imports") as batch:
        batch.drop_constraint(op.f("ck_license_imports_kind"), type_="check")
        batch.drop_column("kind")
    with op.batch_alter_table("assets") as batch:
        batch.drop_column("notes")
    with op.batch_alter_table("branches") as batch:
        batch.drop_column("attributes")
        batch.drop_column("is_active")
