"""At most one open task per step of a case

Revision ID: 0012_task_open_step_guard
Revises: 0011_robot_registry
Create Date: 2026-12-08

A partial unique index on tasks (case_id, step_id) over the open states, so an overlapping
retry of the engine's step_case activity cannot start the same step twice. Duplicates that
already exist (none are expected) are resolved first: the oldest open task of the step stays,
the newer ones are cancelled, their note keeps what it had plus the reason, and their agent
check claim is released. The oldest is kept whatever its progress, and robot runs of a
cancelled duplicate are left as they are (resolved by hand if any exist). No case_events / agent_steps row is written for them (a migration
has no live panel to update, and duplicates are not expected).

The index has no tenant column on purpose: case_id is globally unique, and a task always
belongs to its case's tenant, so any second open task of a case's step is a duplicate
whatever tenant_id it carries.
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
    # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text - built only from the frozen constant OPEN_TASK_STATES, no input
    op.execute(sa.text(
        f"UPDATE tasks SET state = 'cancelled', check_claimed_at = NULL, "
        f"note = COALESCE(note || ' | ', '') || 'duplicate open task of the step (migration 0012)' "
        f"WHERE {OPEN} AND EXISTS (SELECT 1 FROM tasks older WHERE older.case_id = tasks.case_id "
        f"AND older.step_id = tasks.step_id AND older.id < tasks.id "
        f"AND older.{OPEN})"))
    op.create_index(INDEX, "tasks", ["case_id", "step_id"], unique=True,
                    # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text - OPEN is the frozen constant above, no input
                    sqlite_where=sa.text(OPEN), postgresql_where=sa.text(OPEN))


def downgrade() -> None:
    op.drop_index(INDEX, table_name="tasks")
