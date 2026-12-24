"""job_runs and the daily job's alert: the scheduled daily check's last run per tenant

Revision ID: 0029_job_runs
Revises: 0028_violations
Create Date: 2026-12-24

`job_runs` keeps when a tenant's scheduled job last succeeded and failed. `alerts` may be
about the daily job (kind `daily_job`, no license or violation): the CHECK grows by that kind
and a partial unique index keeps one such alert per tenant and day (topic = the day).

Downgrade refuses while a daily-job alert or a job_runs row exists (it never deletes
silently): it stops with the counts and the queries; with both empty it drops the table.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029_job_runs"
down_revision: str | None = "0028_violations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_CHECK = "asset_id IS NOT NULL OR violation_id IS NOT NULL OR kind = 'violations_summary'"
NEW_CHECK = ("asset_id IS NOT NULL OR violation_id IS NOT NULL "
             "OR kind IN ('violations_summary', 'daily_job')")
DAILY = sa.text("kind = 'daily_job'")


def upgrade() -> None:
    op.create_table(
        "job_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("job", sa.String(length=64), nullable=False),
        sa.Column("last_success_at", sa.DateTime(), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=200), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_job_runs_tenant_id_tenants")),
        sa.UniqueConstraint("tenant_id", "job", name="uq_job_runs_tenant_id_job"),
    )
    op.create_index(op.f("ix_job_runs_tenant_id"), "job_runs", ["tenant_id"])
    with op.batch_alter_table("alerts") as batch:
        batch.drop_constraint("ck_alerts_target", type_="check")
        batch.create_check_constraint("ck_alerts_target", NEW_CHECK)
    op.create_index("uq_alerts_daily_job_topic", "alerts", ["tenant_id", "topic"], unique=True,
                    sqlite_where=DAILY, postgresql_where=DAILY)


def downgrade() -> None:
    bind = op.get_bind()
    alerts = bind.execute(
        sa.text("SELECT COUNT(*) FROM alerts WHERE kind = 'daily_job'")).scalar_one()
    runs = bind.execute(sa.text("SELECT COUNT(*) FROM job_runs")).scalar_one()
    if alerts or runs:
        raise RuntimeError(
            f"downgrade 0029 stopped: {alerts} daily-job alert(s) and {runs} job run row(s) "
            "would be lost. Nothing was changed. If a person decides they may go: DELETE "
            "FROM alerts WHERE kind = 'daily_job'; DELETE FROM job_runs; then downgrade "
            "again.")
    op.drop_index("uq_alerts_daily_job_topic", table_name="alerts")
    with op.batch_alter_table("alerts") as batch:
        batch.drop_constraint("ck_alerts_target", type_="check")
        batch.create_check_constraint("ck_alerts_target", OLD_CHECK)
    op.drop_index(op.f("ix_job_runs_tenant_id"), table_name="job_runs")
    op.drop_table("job_runs")
