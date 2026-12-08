"""At most one open task per step of a case

Revision ID: 0012_task_open_step_guard
Revises: 0011_robot_registry
Create Date: 2026-12-08

A partial unique index on tasks (case_id, step_id) over the open states, so an overlapping
retry of the engine's step_case activity cannot start the same step twice. Duplicates that
already exist (none are expected) are resolved first: the oldest open task of the step stays,
the newer ones are cancelled with a note.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_task_open_step_guard"
down_revision: str | None = "0011_robot_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "uq_tasks_open_step"
# Frozen copy of app.models.cases.OPEN_TASK_STATES at this revision.
OPEN_TASK_STATES = ("pending", "assigned", "submitted", "checking", "rejected", "escalated")
OPEN = "state IN ({})".format(", ".join(repr(s) for s in OPEN_TASK_STATES))


def upgrade() -> None:
    op.execute(sa.text(
        f"UPDATE tasks SET state = 'cancelled', "
        f"note = 'duplicate open task of the step (migration 0012)' "
        f"WHERE {OPEN} AND EXISTS (SELECT 1 FROM tasks older WHERE older.case_id = tasks.case_id "
        f"AND older.step_id = tasks.step_id AND older.id < tasks.id "
        f"AND older.{OPEN})"))
    op.create_index(INDEX, "tasks", ["case_id", "step_id"], unique=True,
                    sqlite_where=sa.text(OPEN), postgresql_where=sa.text(OPEN))


def downgrade() -> None:
    op.drop_index(INDEX, table_name="tasks")
