"""Case workflow ids per database: tenants.workflow_key

Revision ID: 0014_tenant_workflow_key
Revises: 0013_human_tasks
Create Date: 2026-12-09

A case workflow id was case-<tenant>-<case id>. A rebuilt database (demo-seed) numbers its
cases from 1 again, so a workflow left on Temporal by the old database met the new case of
the same id. New ids are case-<tenant>-<workflow_key>-<case id>, with a random key made with
each database. Cases that already store a workflow id keep it.
"""
import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_tenant_workflow_key"
down_revision: str | None = "0013_human_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tenants") as batch:
        batch.add_column(sa.Column("workflow_key", sa.String(16), nullable=True))
    bind = op.get_bind()
    for (tid,) in bind.execute(sa.text("SELECT id FROM tenants")).all():
        bind.execute(sa.text("UPDATE tenants SET workflow_key = :k WHERE id = :t"),
                     {"k": secrets.token_hex(6), "t": tid})
    with op.batch_alter_table("tenants") as batch:
        batch.alter_column("workflow_key", existing_type=sa.String(16), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("tenants") as batch:
        batch.drop_column("workflow_key")
