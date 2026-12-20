"""masar batch: Masar requests, batch claims on tasks, Masar branch names (renewal v4 §c, §d)

Revision ID: 0025_masar_batch
Revises: 0024_robot_clients
Create Date: 2026-12-20

- masar_requests: one per case and one case per number (per tenant).
- tasks.batch_claim_id / batch_claimed_until / batch_request_key / batch_attempts: the
  lease of a daily robot's work call.
- branches.masar_branch_name: the branch's name in Masar's list (§j.1).
- robot_definitions / robot_runs: actions masar_open_request, masar_read_reply; mode batch.

Downgrade refuses while a Masar request or a batch robot row exists.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_masar_batch"
down_revision: str | None = "0024_robot_clients"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROBOT_TABLES = ("robot_definitions", "robot_runs")
OLD_ACTIONS = ("submit_renewal", "check_status", "verify_payment", "download_license",
               "lift_suspension", "reissue_license")
NEW_ACTIONS = (*OLD_ACTIONS, "masar_open_request", "masar_read_reply")
OLD_MODES = ("attended", "unattended")
NEW_MODES = (*OLD_MODES, "batch")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _checks(actions: tuple[str, ...], modes: tuple[str, ...]) -> None:
    for table in ROBOT_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(op.f(f"ck_{table}_action"), type_="check")
            batch.create_check_constraint(op.f(f"ck_{table}_action"), _in("action", actions))
            batch.drop_constraint(op.f(f"ck_{table}_mode"), type_="check")
            batch.create_check_constraint(op.f(f"ck_{table}_mode"), _in("mode", modes))


def upgrade() -> None:
    op.create_table(
        "masar_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("request_no", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("closure", sa.Boolean(), nullable=True),
        sa.Column("reply_text", sa.Text(), nullable=True),
        sa.Column("replied_at", sa.DateTime(), nullable=True),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("opened_run_id", sa.Integer(), nullable=True),
        sa.Column("reply_run_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_masar_requests")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_masar_requests_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"],
                                name=op.f("fk_masar_requests_case_id_cases")),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"],
                                name=op.f("fk_masar_requests_task_id_tasks")),
        sa.ForeignKeyConstraint(["opened_run_id"], ["robot_runs.id"],
                                name=op.f("fk_masar_requests_opened_run_id_robot_runs")),
        sa.ForeignKeyConstraint(["reply_run_id"], ["robot_runs.id"],
                                name=op.f("fk_masar_requests_reply_run_id_robot_runs")),
        sa.UniqueConstraint("tenant_id", "request_no",
                            name="uq_masar_requests_tenant_id_request_no"),
        sa.UniqueConstraint("tenant_id", "case_id", name="uq_masar_requests_tenant_id_case_id"),
        sa.CheckConstraint(_in("state", ("opened", "replied")),
                           name=op.f("ck_masar_requests_state")),
    )
    op.create_index(op.f("ix_masar_requests_tenant_id"), "masar_requests", ["tenant_id"])
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("batch_claim_id", sa.String(40), nullable=True))
        batch.add_column(sa.Column("batch_claimed_until", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("batch_request_key", sa.String(64), nullable=True))
        batch.add_column(sa.Column("batch_attempts", sa.Integer(), nullable=False,
                                   server_default="0"))
        batch.create_index(op.f("ix_tasks_batch_claim_id"), ["batch_claim_id"])
    with op.batch_alter_table("branches") as batch:
        batch.add_column(sa.Column("masar_branch_name", sa.String(200), nullable=True))
    _checks(NEW_ACTIONS, NEW_MODES)


def downgrade() -> None:
    bind = op.get_bind()
    requests = bind.execute(sa.text("SELECT count(*) FROM masar_requests")).scalar()
    robots = 0
    for name in ROBOT_TABLES:
        table = sa.table(name, sa.column("action"), sa.column("mode"))
        robots += bind.execute(sa.select(sa.func.count()).select_from(table).where(
            sa.or_(table.c.action.in_(NEW_ACTIONS[len(OLD_ACTIONS):]),
                   table.c.mode == "batch"))).scalar()
    if requests or robots:
        raise RuntimeError(
            f"cannot downgrade: {requests} Masar request(s) and {robots} batch robot row(s) "
            "exist; remove them first")
    _checks(OLD_ACTIONS, OLD_MODES)
    with op.batch_alter_table("branches") as batch:
        batch.drop_column("masar_branch_name")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_index(op.f("ix_tasks_batch_claim_id"))
        batch.drop_column("batch_attempts")
        batch.drop_column("batch_request_key")
        batch.drop_column("batch_claimed_until")
        batch.drop_column("batch_claim_id")
    op.drop_index(op.f("ix_masar_requests_tenant_id"), table_name="masar_requests")
    op.drop_table("masar_requests")
