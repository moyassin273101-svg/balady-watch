"""intake cleanup marks: license_drafts.file_deleted_at, license_imports.purged_at

Revision ID: 0019_intake_cleanup_marks
Revises: 0018_license_imports
Create Date: 2026-12-14

`python cli.py intake-cleanup` deletes the file of an unconfirmed draft and empties the cells
of an uncommitted import some days after they expired; these columns record when. Downgrade
drops the two columns: the files and cells that were removed stay removed.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_intake_cleanup_marks"
down_revision: str | None = "0018_license_imports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("license_drafts") as batch:
        batch.add_column(sa.Column("file_deleted_at", sa.DateTime(), nullable=True))
    with op.batch_alter_table("license_imports") as batch:
        batch.add_column(sa.Column("purged_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("license_imports") as batch:
        batch.drop_column("purged_at")
    with op.batch_alter_table("license_drafts") as batch:
        batch.drop_column("file_deleted_at")
