"""robot_clients: machine callers of the batch robot routes (renewal v4 design §g)

Revision ID: 0024_robot_clients
Revises: 0023_step_outcomes
Create Date: 2026-12-20

One row per batch robot token: tenant, key, the token's SHA-256 (never the token), the
allowed batch actions, active flag and expiry (at most a year). Downgrade drops the table:
every robot client token stops working, which is what an older version expects.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_robot_clients"
down_revision: str | None = "0023_step_outcomes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "robot_clients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("display_name_ar", sa.String(200), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("actions", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("rotated_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_robot_clients")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_robot_clients_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],
                                name=op.f("fk_robot_clients_created_by_users")),
        sa.UniqueConstraint("tenant_id", "key", name="uq_robot_clients_tenant_id_key"),
        sa.UniqueConstraint("token_hash", name=op.f("uq_robot_clients_token_hash")),
    )
    op.create_index(op.f("ix_robot_clients_tenant_id"), "robot_clients", ["tenant_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_robot_clients_tenant_id"), table_name="robot_clients")
    op.drop_table("robot_clients")
