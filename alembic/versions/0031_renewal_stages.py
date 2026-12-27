"""renewal stages (v5): a step's stage and proof, the Balady request entered by hand

Revision ID: 0031_renewal_stages
Revises: 0030_robot_consoles
Create Date: 2026-12-27

- `template_steps.stage`, `template_steps.proof`: the numbered stage a step belongs to and
  the proof it needs (NULL for every template before v5: v3 and v4 rows are not touched).
- `cases.portal_request_no`, `cases.portal_submitted_at`: stage 3's proof when a person
  submitted on Balady by hand (the robot's is in its run).
- robot_definitions / robot_runs: actions read_nafath_status, attach_documents.

Downgrade refuses while a staged template step, a request entered by hand or a robot row
of the new actions exists (it never deletes silently): it stops with the counts.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031_renewal_stages"
down_revision: str | None = "0030_robot_consoles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROBOT_TABLES = ("robot_definitions", "robot_runs")
OLD_ACTIONS = ("submit_renewal", "check_status", "verify_payment", "download_license",
               "lift_suspension", "reissue_license", "masar_open_request",
               "masar_read_reply")
STAGE_ACTIONS = ("read_nafath_status", "attach_documents")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _checks(actions: tuple[str, ...]) -> None:
    for table in ROBOT_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(op.f(f"ck_{table}_action"), type_="check")
            batch.create_check_constraint(op.f(f"ck_{table}_action"), _in("action", actions))


def upgrade() -> None:
    with op.batch_alter_table("template_steps") as batch:
        batch.add_column(sa.Column("stage", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("proof", sa.JSON(), nullable=True))
    with op.batch_alter_table("cases") as batch:
        batch.add_column(sa.Column("portal_request_no", sa.String(64), nullable=True))
        batch.add_column(sa.Column("portal_submitted_at", sa.DateTime(), nullable=True))
    _checks((*OLD_ACTIONS, *STAGE_ACTIONS))


def _count(table: sa.TableClause, condition: sa.ColumnElement[bool]) -> int:
    return op.get_bind().execute(
        sa.select(sa.func.count()).select_from(table).where(condition)).scalar() or 0


def downgrade() -> None:
    steps = sa.table("template_steps", sa.column("stage"))
    cases = sa.table("cases", sa.column("portal_request_no"))
    staged = _count(steps, steps.c.stage.is_not(None))
    by_hand = _count(cases, cases.c.portal_request_no.is_not(None))
    robots = 0
    for name in ROBOT_TABLES:
        table = sa.table(name, sa.column("action"))
        robots += _count(table, table.c.action.in_(STAGE_ACTIONS))
    if staged or by_hand or robots:
        raise RuntimeError(
            f"cannot downgrade: {staged} staged template step(s) (a v5 template is stored: "
            "SELECT * FROM template_steps WHERE stage IS NOT NULL), "
            f"{by_hand} case(s) with a Balady request entered by hand "
            "(SELECT id FROM cases WHERE portal_request_no IS NOT NULL) and "
            f"{robots} robot row(s) of the actions {', '.join(STAGE_ACTIONS)} exist; "
            "remove them first. Nothing was changed.")
    _checks(OLD_ACTIONS)
    with op.batch_alter_table("cases") as batch:
        batch.drop_column("portal_submitted_at")
        batch.drop_column("portal_request_no")
    with op.batch_alter_table("template_steps") as batch:
        batch.drop_column("proof")
        batch.drop_column("stage")
