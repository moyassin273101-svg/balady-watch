"""robot_consoles, the console's reservation on robot_runs, robot console alerts

Revision ID: 0030_robot_consoles
Revises: 0029_job_runs
Create Date: 2026-12-24

- `robot_consoles`: one row per robot PC (device user), its state and last heartbeat.
- `robot_runs.console_id`, `reserved_at`, `reservations`: which console reserved a ready run
  and when (a reservation not started in time is released).
- `alerts`: kind `robot_console` (no license or violation), `topic` widened to 64 and a
  partial unique index on (tenant_id, topic) for that kind.

Downgrade refuses while a console, a reserved run or a robot console alert exists (it never
deletes silently): it stops with the counts and the queries.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_robot_consoles"
down_revision: str | None = "0029_job_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_CHECK = ("asset_id IS NOT NULL OR violation_id IS NOT NULL "
             "OR kind IN ('violations_summary', 'daily_job')")
NEW_CHECK = ("asset_id IS NOT NULL OR violation_id IS NOT NULL "
             "OR kind IN ('violations_summary', 'daily_job', 'robot_console')")
CONSOLE = sa.text("kind = 'robot_console'")


def upgrade() -> None:
    op.create_table(
        "robot_consoles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_robot_consoles_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                name=op.f("fk_robot_consoles_user_id_users")),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_robot_consoles_tenant_id_user_id"),
        sa.CheckConstraint("state IN ('idle', 'busy', 'offline')",
                           name=op.f("ck_robot_consoles_state")),
    )
    op.create_index(op.f("ix_robot_consoles_tenant_id"), "robot_consoles", ["tenant_id"])
    with op.batch_alter_table("robot_runs") as batch:
        batch.add_column(sa.Column("console_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("reserved_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("reservations", sa.Integer(), nullable=False,
                                   server_default="0"))
        batch.create_foreign_key("fk_robot_runs_console_id_robot_consoles", "robot_consoles",
                                 ["console_id"], ["id"])
        batch.create_index("ix_robot_runs_console_id", ["console_id"])
    with op.batch_alter_table("alerts") as batch:
        batch.alter_column("topic", existing_type=sa.String(length=16),
                           type_=sa.String(length=64))
        batch.drop_constraint("ck_alerts_target", type_="check")
        batch.create_check_constraint("ck_alerts_target", NEW_CHECK)
    op.create_index("uq_alerts_robot_console_topic", "alerts", ["tenant_id", "topic"],
                    unique=True, sqlite_where=CONSOLE, postgresql_where=CONSOLE)


def downgrade() -> None:
    bind = op.get_bind()
    queries = {
        "consoles": "SELECT COUNT(*) FROM robot_consoles",
        "reserved runs": "SELECT COUNT(*) FROM robot_runs WHERE console_id IS NOT NULL",
        "console alerts": "SELECT COUNT(*) FROM alerts WHERE kind = 'robot_console'",
    }
    count = {name: bind.execute(sa.text(sql)).scalar_one() for name, sql in queries.items()}
    if any(count.values()):
        raise RuntimeError(
            f"downgrade 0030 stopped: rows would be lost ({count}). Nothing was changed. If "
            "a person decides they may go: DELETE FROM alerts WHERE kind = 'robot_console'; "
            "UPDATE robot_runs SET console_id = NULL; DELETE FROM robot_consoles; then "
            "downgrade again.")
    op.drop_index("uq_alerts_robot_console_topic", table_name="alerts")
    with op.batch_alter_table("alerts") as batch:
        batch.drop_constraint("ck_alerts_target", type_="check")
        batch.create_check_constraint("ck_alerts_target", OLD_CHECK)
        batch.alter_column("topic", existing_type=sa.String(length=64),
                           type_=sa.String(length=16))
    with op.batch_alter_table("robot_runs") as batch:
        batch.drop_index("ix_robot_runs_console_id")
        batch.drop_constraint("fk_robot_runs_console_id_robot_consoles", type_="foreignkey")
        batch.drop_column("reservations")
        batch.drop_column("reserved_at")
        batch.drop_column("console_id")
    op.drop_index(op.f("ix_robot_consoles_tenant_id"), table_name="robot_consoles")
    op.drop_table("robot_consoles")
