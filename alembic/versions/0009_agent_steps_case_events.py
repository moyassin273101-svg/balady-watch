"""agent steps and the case event outbox

Revision ID: 0009_agent_steps_case_events
Revises: 0008_robot_runs
Create Date: 2026-12-08

DESIGN.md §9 (P2.3). `agent_steps`: one row per agent decision. `case_events`: append-only
outbox behind GET /cases/{id}/events/stream (moved here from P2.4, see docs/DECISIONS.md).
Value lists are frozen copies of app.models.agent at this revision.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_agent_steps_case_events"
down_revision: str | None = "0008_robot_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AGENT_DECISIONS = ("approved", "rejected", "retry", "info", "handoff_human")
EVENT_TYPES = ("agent_step", "robot_step", "robot_run", "task", "case")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "agent_steps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=True),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("tool", sa.String(length=64), nullable=False),
        sa.Column("summary_ar", sa.Text(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=True),
        sa.Column("output_json", sa.JSON(), nullable=True),
        sa.Column("trace_id", sa.String(length=128), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.CheckConstraint(_in("decision", AGENT_DECISIONS),
                           name=op.f("ck_agent_steps_decision")),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1",
                           name=op.f("ck_agent_steps_confidence")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],
                                name=op.f("fk_agent_steps_case_id_cases")),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"],
                                name=op.f("fk_agent_steps_task_id_tasks")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_agent_steps_tenant_id_tenants")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_steps")),
    )
    op.create_index("ix_agent_steps_case_id_id", "agent_steps", ["case_id", "id"])
    op.create_index(op.f("ix_agent_steps_task_id"), "agent_steps", ["task_id"])
    op.create_index(op.f("ix_agent_steps_tenant_id"), "agent_steps", ["tenant_id"])

    op.create_table(
        "case_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.CheckConstraint(_in("type", EVENT_TYPES), name=op.f("ck_case_events_type")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],
                                name=op.f("fk_case_events_case_id_cases")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_case_events_tenant_id_tenants")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_events")),
    )
    op.create_index("ix_case_events_case_id_id", "case_events", ["case_id", "id"])
    op.create_index(op.f("ix_case_events_tenant_id"), "case_events", ["tenant_id"])


def downgrade() -> None:
    # Indexes go with their tables.
    op.drop_table("case_events")
    op.drop_table("agent_steps")
