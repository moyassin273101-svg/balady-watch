"""step outcomes: a finished step's outcome can choose the next step (renewal v4 §b)

Revision ID: 0023_step_outcomes
Revises: 0022_in_renewal
Create Date: 2026-12-20

- template_steps.outcomes (JSON list) and template_steps.next_by_outcome (JSON map
  outcome → step key or "end"): NULL for every existing step, which stays linear.
- tasks.outcome: the outcome a finished task reported.
- cases.outcome: set when an outcome ended the case (no renewed license is expected).

Downgrade refuses while any of them holds a value: the older code would ignore it and move
a case down the wrong path.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_step_outcomes"
down_revision: str | None = "0022_in_renewal"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, column) pairs that must be empty before a downgrade.
FILLED = (("template_steps", "outcomes"), ("template_steps", "next_by_outcome"),
          ("tasks", "outcome"), ("cases", "outcome"))


def upgrade() -> None:
    with op.batch_alter_table("template_steps") as batch:
        batch.add_column(sa.Column("outcomes", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("next_by_outcome", sa.JSON(), nullable=True))
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("outcome", sa.String(32), nullable=True))
    with op.batch_alter_table("cases") as batch:
        batch.add_column(sa.Column("outcome", sa.String(32), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    for table, column in FILLED:
        t = sa.table(table, sa.column(column))
        found = bind.execute(sa.select(sa.func.count()).select_from(t)
                             .where(t.c[column].is_not(None))).scalar()
        if found:
            raise RuntimeError(f"cannot downgrade: {found} row(s) of {table}.{column} hold "
                               "a step outcome; the older code would ignore it")
    with op.batch_alter_table("cases") as batch:
        batch.drop_column("outcome")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("outcome")
    with op.batch_alter_table("template_steps") as batch:
        batch.drop_column("next_by_outcome")
        batch.drop_column("outcomes")
