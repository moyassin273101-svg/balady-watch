"""The request that wrote a case event: case_events.request_id

Revision ID: 0015_case_event_request_id
Revises: 0014_tenant_workflow_key
Create Date: 2026-12-11

The API request id (X-Request-ID) of the write that emitted the event. The relay passes it
to Temporal as a header, so the worker's workflow and activity logs carry the same id as the
API's. Nullable: events written outside a request (the worker, the CLI) have none, and
existing rows stay NULL.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_case_event_request_id"
down_revision: str | None = "0014_tenant_workflow_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("case_events") as batch:
        batch.add_column(sa.Column("request_id", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("case_events") as batch:
        batch.drop_column("request_id")
