"""baseline: the MVP schema as created by create_all before Alembic

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-05

Pre-Alembic SQLite databases with exactly these tables are stamped at this revision by
app.migrations.upgrade_to_head, then upgraded, so their data is kept.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
    )
    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("city", sa.String()),
        sa.Column("municipality", sa.String()),
        sa.Column("manager_name", sa.String()),
        sa.Column("manager_phone", sa.String()),
    )
    op.create_table(
        "licenses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("branch_id", sa.Integer(), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("number", sa.String()),
        sa.Column("issue_date", sa.Date()),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String()),
        sa.Column("source_file", sa.String()),
    )
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("license_id", sa.Integer(), sa.ForeignKey("licenses.id"), nullable=False),
        sa.Column("level", sa.String(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime()),
    )
    op.create_table(
        "renewal_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("license_id", sa.Integer(), sa.ForeignKey("licenses.id"), nullable=False),
        sa.Column("status", sa.String()),
        sa.Column("log", sa.Text()),
        sa.Column("created_at", sa.DateTime()),
    )


def downgrade() -> None:
    for table in ("renewal_jobs", "alerts", "licenses", "branches", "companies"):
        op.drop_table(table)
