"""Human tasks (P2.5): task emails and the SLA stage of a task

Revision ID: 0013_human_tasks
Revises: 0012_task_open_step_guard
Create Date: 2026-12-08

- notifications: the email outbox (DESIGN §5/§9). The link token's SHA-256 only.
- tasks.sla_stage: how far the SLA reminders went (0 none, 1 reminder at 50%, 2 overdue at
  100%, 3 escalated at 150%), so a reminder is never sent twice.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_human_tasks"
down_revision: str | None = "0012_task_open_step_guard"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies of app.models.notify at this revision.
NOTIFY_KINDS = ("assigned", "reminder", "overdue", "escalated", "returned", "nafath")
NOTIFY_STATUSES = ("queued", "sending", "sent", "failed", "cancelled")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(), nullable=True),
        sa.Column("token_used_at", sa.DateTime(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("claimed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.CheckConstraint(_in("kind", NOTIFY_KINDS), name=op.f("ck_notifications_kind")),
        sa.CheckConstraint(_in("status", NOTIFY_STATUSES),
                           name=op.f("ck_notifications_status")),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"],
                                name=op.f("fk_notifications_task_id_tasks")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                name=op.f("fk_notifications_user_id_users")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_notifications_tenant_id_tenants")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_notifications_token_hash")),
    )
    op.create_index("ix_notifications_status_id", "notifications", ["status", "id"])
    op.create_index(op.f("ix_notifications_task_id"), "notifications", ["task_id"])
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"])
    op.create_index(op.f("ix_notifications_tenant_id"), "notifications", ["tenant_id"])
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("sla_stage", sa.Integer(), nullable=False,
                                   server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("sla_stage")
    op.drop_index(op.f("ix_notifications_tenant_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_task_id"), table_name="notifications")
    op.drop_index("ix_notifications_status_id", table_name="notifications")
    op.drop_table("notifications")
