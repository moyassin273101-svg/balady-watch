"""Robot registry: admin-managed robot definitions, robot and contract versions per run

Revision ID: 0011_robot_registry
Revises: 0010_task_check_claim
Create Date: 2026-12-08

- robot_definitions: one UiPath process serves one action at most once per tenant
  (a process may serve several actions: Balady_License does all four).
- robot_runs.robot_version / contract_version: what the robot reported with its result
  (out_RobotVersion / out_ContractVersion, docs/rpa/BALADY_ROBOT_CONTRACT.md §4).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_robot_registry"
down_revision: str | None = "0010_task_check_claim"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UQ = "uq_robot_definitions_tenant_id_process_action"


def upgrade() -> None:
    with op.batch_alter_table("robot_definitions") as batch:
        batch.create_unique_constraint(UQ, ["tenant_id", "uipath_process_name", "action"])
    with op.batch_alter_table("robot_runs") as batch:
        batch.add_column(sa.Column("robot_version", sa.String(64), nullable=True))
        batch.add_column(sa.Column("contract_version", sa.String(16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("robot_runs") as batch:
        batch.drop_column("contract_version")
        batch.drop_column("robot_version")
    with op.batch_alter_table("robot_definitions") as batch:
        batch.drop_constraint(UQ, type_="unique")
