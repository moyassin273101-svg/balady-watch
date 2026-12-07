"""tasks.check_claimed_at: the lease of a running agent check

Revision ID: 0010_task_check_claim
Revises: 0009_agent_steps_case_events
Create Date: 2026-12-08

A second run_check() on the same task must do nothing while the first one runs
(docs/DECISIONS.md 2026-12-08). The claim is one atomic UPDATE on this column.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_task_check_claim"
down_revision: str | None = "0009_agent_steps_case_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("check_claimed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("check_claimed_at")
