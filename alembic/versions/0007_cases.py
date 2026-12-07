"""workflow templates, template steps, renewal cases and tasks

Revision ID: 0007_cases
Revises: 0006_user_roles_unique
Create Date: 2026-12-07

DESIGN.md §9 (P2.1). Templates come from code (app/templates.py) and are written by
app.services.templates.ensure_templates(), not by this migration. One running case per asset
is a partial unique index. State lists are frozen copies of app.models.cases at this revision.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_cases"
down_revision: str | None = "0006_user_roles_unique"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STEP_TYPES = ("robot", "human", "approval", "agent_check")
CASE_STATES = ("open", "in_progress", "waiting_human", "escalated", "closed", "cancelled")
ACTIVE_CASE_STATES = ("open", "in_progress", "waiting_human", "escalated")
TASK_STATES = ("pending", "assigned", "submitted", "checking", "done", "rejected",
               "escalated", "cancelled", "skipped")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _tenant_fk(table: str) -> sa.Column:
    return sa.Column("tenant_id", sa.String(64),
                     sa.ForeignKey("tenants.id", name=op.f(f"fk_{table}_tenant_id_tenants")),
                     nullable=False)


def upgrade() -> None:
    op.create_table(
        "workflow_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("asset_kind", sa.String(64), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        _tenant_fk("workflow_templates"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_templates")),
        sa.UniqueConstraint("tenant_id", "kind", "version",
                            name=op.f("uq_workflow_templates_tenant_id_kind_version")),
    )
    op.create_index(op.f("ix_workflow_templates_tenant_id"), "workflow_templates",
                    ["tenant_id"])

    op.create_table(
        "template_steps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(),
                  sa.ForeignKey("workflow_templates.id",
                                name=op.f("fk_template_steps_template_id_workflow_templates")),
                  nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("default_role", sa.String(64), nullable=True),
        sa.Column("sla_minutes", sa.Integer(), nullable=True),
        sa.Column("requires_evidence", sa.Boolean(), nullable=False),
        sa.Column("check_strategy", sa.String(64), nullable=True),
        _tenant_fk("template_steps"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_template_steps")),
        sa.UniqueConstraint("template_id", "seq", name=op.f("uq_template_steps_template_id_seq")),
        sa.UniqueConstraint("template_id", "key", name=op.f("uq_template_steps_template_id_key")),
        sa.CheckConstraint(_in("type", STEP_TYPES), name=op.f("ck_template_steps_type")),
    )
    op.create_index(op.f("ix_template_steps_tenant_id"), "template_steps", ["tenant_id"])

    op.create_table(
        "cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(),
                  sa.ForeignKey("assets.id", name=op.f("fk_cases_asset_id_assets")),
                  nullable=False),
        sa.Column("template_id", sa.Integer(),
                  sa.ForeignKey("workflow_templates.id",
                                name=op.f("fk_cases_template_id_workflow_templates")),
                  nullable=False),
        sa.Column("temporal_workflow_id", sa.String(128), nullable=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        _tenant_fk("cases"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cases")),
        sa.CheckConstraint(_in("state", CASE_STATES), name=op.f("ck_cases_state")),
    )
    op.create_index(op.f("ix_cases_tenant_id"), "cases", ["tenant_id"])
    op.create_index(op.f("ix_cases_asset_id"), "cases", ["asset_id"])
    op.create_index(op.f("ix_cases_template_id"), "cases", ["template_id"])
    where = sa.text(_in("state", ACTIVE_CASE_STATES))
    op.create_index(op.f("uq_cases_active_asset"), "cases", ["tenant_id", "asset_id"],
                    unique=True, sqlite_where=where, postgresql_where=where)

    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(),
                  sa.ForeignKey("cases.id", name=op.f("fk_tasks_case_id_cases")),
                  nullable=False),
        sa.Column("step_id", sa.Integer(),
                  sa.ForeignKey("template_steps.id",
                                name=op.f("fk_tasks_step_id_template_steps")),
                  nullable=False),
        sa.Column("assignee_id", sa.Integer(),
                  sa.ForeignKey("users.id", name=op.f("fk_tasks_assignee_id_users")),
                  nullable=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("assigned_at", sa.DateTime(), nullable=True),
        sa.Column("due_at", sa.DateTime(), nullable=True),
        sa.Column("completed_by", sa.Integer(),
                  sa.ForeignKey("users.id", name=op.f("fk_tasks_completed_by_users")),
                  nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("evidence_file_id", sa.Integer(), nullable=True),
        sa.Column("check_result", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        _tenant_fk("tasks"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
        sa.CheckConstraint(_in("state", TASK_STATES), name=op.f("ck_tasks_state")),
    )
    op.create_index(op.f("ix_tasks_tenant_id"), "tasks", ["tenant_id"])
    op.create_index(op.f("ix_tasks_case_id"), "tasks", ["case_id"])
    op.create_index(op.f("ix_tasks_step_id"), "tasks", ["step_id"])
    op.create_index(op.f("ix_tasks_assignee_id"), "tasks", ["assignee_id"])


def downgrade() -> None:
    op.drop_table("tasks")
    op.drop_table("cases")
    op.drop_table("template_steps")
    op.drop_table("workflow_templates")
