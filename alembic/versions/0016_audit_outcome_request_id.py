"""audit_log.outcome and audit_log.request_id

Revision ID: 0016_audit_outcome_request_id
Revises: 0015_case_event_request_id
Create Date: 2026-12-12

Every audit row says how the operation ended (`success`, `denied` for a refused attempt,
`failed`) and which request wrote it (the X-Request-ID of the API call, or the request
that woke the case workflow), so a row can be matched with the log lines of the same
request. Existing rows become `success` with no request id.

Plain ADD/DROP COLUMN, not batch mode: on SQLite a batch drop re-creates the table, and the
append-only triggers of migration 0005 would be lost with the old one.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_audit_outcome_request_id"
down_revision: str | None = "0015_case_event_request_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("audit_log", sa.Column("outcome", sa.String(16), nullable=False,
                                         server_default="success"))
    op.add_column("audit_log", sa.Column("request_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("audit_log", "request_id")
    op.drop_column("audit_log", "outcome")
