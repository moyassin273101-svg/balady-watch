"""batch claim client: the robot client that holds a task's batch lease (renewal v4 §c)

Revision ID: 0026_batch_claim_client
Revises: 0025_masar_batch
Create Date: 2026-12-21

tasks.batch_client_id: a repeated work call with the same request_key returns the held
claim only to the client (and action) that made it. Downgrade drops the column (a lease
in progress is simply forgotten; the next work call claims the task again).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_batch_claim_client"
down_revision: str | None = "0025_masar_batch"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("batch_client_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(op.f("fk_tasks_batch_client_id_robot_clients"),
                                 "robot_clients", ["batch_client_id"], ["id"])
        batch.create_index(op.f("ix_tasks_batch_client_id"), ["batch_client_id"])


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_index(op.f("ix_tasks_batch_client_id"))
        batch.drop_constraint(op.f("fk_tasks_batch_client_id_robot_clients"),
                              type_="foreignkey")
        batch.drop_column("batch_client_id")
