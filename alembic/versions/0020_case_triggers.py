"""case triggers: which template and robot run for which license situation

Revision ID: 0020_case_triggers
Revises: 0019_intake_cleanup_marks
Create Date: 2026-12-14

- case_triggers: the admin's link (asset kind x situation -> template, robot, enabled). No
  rows are inserted here: the service creates each tenant's default rows on first use
  (expiring -> the kind's renewal template, enabled; suspended / cancelled present but
  disabled), so behaviour does not change on deploy.
- cases.trigger (existing cases: 'expiring') and cases.robot_definition_id: a case keeps the
  situation and the robot it started with.
- One running case per asset AND situation (was: per asset).
- Robot actions lift_suspension and reissue_license join the two action checks.

Downgrade refuses while a case of another situation exists or a robot uses a new action:
dropping the columns would turn those cases into renewals.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_case_triggers"
down_revision: str | None = "0019_intake_cleanup_marks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies (a migration never imports the models' lists).
TRIGGERS = ("expiring", "suspended", "cancelled")
ACTIVE = ("open", "in_progress", "waiting_human", "escalated")
OLD_ACTIONS = ("submit_renewal", "check_status", "verify_payment", "download_license")
NEW_ACTIONS = (*OLD_ACTIONS, "lift_suspension", "reissue_license")
ACTION_TABLES = ("robot_definitions", "robot_runs")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _actions(values: tuple[str, ...]) -> None:
    for table in ACTION_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(op.f(f"ck_{table}_action"), type_="check")
            batch.create_check_constraint(op.f(f"ck_{table}_action"), _in("action", values))


def upgrade() -> None:
    op.create_table(
        "case_triggers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("asset_kind", sa.String(64), nullable=False),
        sa.Column("trigger", sa.String(16), nullable=False),
        sa.Column("template_key", sa.String(64), nullable=False),
        sa.Column("robot_definition_id", sa.Integer(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_triggers")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_case_triggers_tenant_id_tenants")),
        sa.ForeignKeyConstraint(
            ["robot_definition_id"], ["robot_definitions.id"],
            name=op.f("fk_case_triggers_robot_definition_id_robot_definitions")),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"],
                                name=op.f("fk_case_triggers_updated_by_users")),
        sa.UniqueConstraint("tenant_id", "asset_kind", "trigger",
                            name="uq_case_triggers_tenant_id_asset_kind_trigger"),
        sa.CheckConstraint(_in("trigger", TRIGGERS), name=op.f("ck_case_triggers_trigger")),
    )
    op.create_index(op.f("ix_case_triggers_tenant_id"), "case_triggers", ["tenant_id"])
    op.drop_index(op.f("uq_cases_active_asset"), table_name="cases")
    with op.batch_alter_table("cases") as batch:
        batch.add_column(sa.Column("trigger", sa.String(16), nullable=False,
                                   server_default="expiring"))
        batch.add_column(sa.Column("robot_definition_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(op.f("fk_cases_robot_definition_id_robot_definitions"),
                                 "robot_definitions", ["robot_definition_id"], ["id"])
        batch.create_check_constraint(op.f("ck_cases_trigger"), _in("trigger", TRIGGERS))
    where = sa.text(_in("state", ACTIVE))
    op.create_index("uq_cases_active_asset_trigger", "cases",
                    ["tenant_id", "asset_id", "trigger"], unique=True,
                    sqlite_where=where, postgresql_where=where)
    _actions(NEW_ACTIONS)


def downgrade() -> None:
    bind = op.get_bind()
    others = bind.execute(sa.text(
        'SELECT count(*) FROM cases WHERE "trigger" <> \'expiring\'')).scalar()
    added = NEW_ACTIONS[len(OLD_ACTIONS):]
    robots = 0
    for name in ACTION_TABLES:
        table = sa.table(name, sa.column("action"))
        robots += bind.execute(sa.select(sa.func.count()).select_from(table)
                               .where(table.c.action.in_(added))).scalar()
    if others or robots:
        raise RuntimeError(
            f"cannot downgrade: {others} case(s) of a suspended/cancelled situation and "
            f"{robots} robot row(s) with a new action exist; close or remove them first")
    _actions(OLD_ACTIONS)
    op.drop_index("uq_cases_active_asset_trigger", table_name="cases")
    with op.batch_alter_table("cases") as batch:
        batch.drop_constraint(op.f("ck_cases_trigger"), type_="check")
        batch.drop_constraint(op.f("fk_cases_robot_definition_id_robot_definitions"),
                              type_="foreignkey")
        batch.drop_column("robot_definition_id")
        batch.drop_column("trigger")
    where = sa.text(_in("state", ACTIVE))
    op.create_index(op.f("uq_cases_active_asset"), "cases", ["tenant_id", "asset_id"],
                    unique=True, sqlite_where=where, postgresql_where=where)
    op.drop_index(op.f("ix_case_triggers_tenant_id"), table_name="case_triggers")
    op.drop_table("case_triggers")
