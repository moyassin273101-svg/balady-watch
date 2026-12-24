"""violations: municipal violations read by the snapshot robot (docs/rpa/SNAPSHOT_CONTRACT.md)

Revision ID: 0028_violations
Revises: 0027_case_settings
Create Date: 2026-12-24

One row per (tenant, violation number). Alerts become about a license or a violation:
`alerts.asset_id` nullable, `violation_id` (FK), `kind` (license by default, every existing row
stays license), `topic`; CHECK asset_id or violation_id set; one alert per (violation, topic).

Downgrade **refuses** while any violation alert exists (it would have to delete them, and it
never deletes silently): it stops with a count and the query that removes them, to be run by
a person who decides it. With none, it drops the columns and the table.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_violations"
down_revision: str | None = "0027_case_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "violations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("violation_no", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("detected_on", sa.Date(), nullable=True),
        sa.Column("license_no", sa.String(length=64), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("municipality", sa.String(length=200), nullable=True),
        sa.Column("regulation_item", sa.String(length=500), nullable=True),
        sa.Column("repeat_count", sa.Integer(), nullable=True),
        sa.Column("units", sa.Integer(), nullable=True),
        sa.Column("objection_deadline", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("fine_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("invoice_status", sa.String(length=16), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("review_reason", sa.String(length=200), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("alerted_at", sa.DateTime(), nullable=True),
        sa.Column("deadline_alerted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_violations_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"],
                                name=op.f("fk_violations_asset_id_assets")),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"],
                                name=op.f("fk_violations_branch_id_branches")),
        sa.UniqueConstraint("tenant_id", "violation_no",
                            name="uq_violations_tenant_id_violation_no"),
    )
    op.create_index(op.f("ix_violations_tenant_id"), "violations", ["tenant_id"])
    op.create_index(op.f("ix_violations_asset_id"), "violations", ["asset_id"])
    op.create_index(op.f("ix_violations_branch_id"), "violations", ["branch_id"])
    with op.batch_alter_table("alerts") as batch:
        batch.add_column(sa.Column("kind", sa.String(length=32), nullable=False,
                                   server_default="license"))
        batch.add_column(sa.Column("violation_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("topic", sa.String(length=16), nullable=True))
        batch.alter_column("asset_id", existing_type=sa.Integer(), nullable=True)
        batch.create_foreign_key(op.f("fk_alerts_violation_id_violations"), "violations",
                                 ["violation_id"], ["id"])
        batch.create_index(op.f("ix_alerts_violation_id"), ["violation_id"])
        batch.create_unique_constraint("uq_alerts_violation_id_topic",
                                       ["violation_id", "topic"])
        batch.create_check_constraint(
            "ck_alerts_target",
            "asset_id IS NOT NULL OR violation_id IS NOT NULL OR kind = 'violations_summary'")
    op.create_table(
        "violation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("run_key", sa.String(length=64), nullable=False),
        sa.Column("first_import", sa.Boolean(), nullable=False),
        sa.Column("summary_alert_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"],
                                name=op.f("fk_violation_runs_tenant_id_tenants")),
        sa.ForeignKeyConstraint(["summary_alert_id"], ["alerts.id"],
                                name=op.f("fk_violation_runs_summary_alert_id_alerts")),
        sa.UniqueConstraint("tenant_id", "run_key", name="uq_violation_runs_tenant_id_run_key"),
    )
    op.create_index(op.f("ix_violation_runs_tenant_id"), "violation_runs", ["tenant_id"])


def downgrade() -> None:
    bind = op.get_bind()
    counts = {name: bind.execute(sa.text(sql)).scalar_one() for name, sql in (
        ("violations", "SELECT COUNT(*) FROM violations"),
        ("violation_runs", "SELECT COUNT(*) FROM violation_runs"),
        ("violation alerts",
         "SELECT COUNT(*) FROM alerts WHERE kind <> 'license' OR asset_id IS NULL"))}
    if any(counts.values()):
        raise RuntimeError(
            f"downgrade 0028 stopped: {counts} would be lost. Nothing was changed. If a person "
            "decides they may go, run in this order: DELETE FROM violation_runs; DELETE FROM "
            "alerts WHERE kind <> 'license' OR asset_id IS NULL; DELETE FROM violations; "
            "then downgrade again.")
    op.drop_index(op.f("ix_violation_runs_tenant_id"), table_name="violation_runs")
    op.drop_table("violation_runs")
    with op.batch_alter_table("alerts") as batch:
        batch.drop_constraint("ck_alerts_target", type_="check")
        batch.drop_constraint("uq_alerts_violation_id_topic", type_="unique")
        batch.drop_index(op.f("ix_alerts_violation_id"))
        batch.drop_constraint(op.f("fk_alerts_violation_id_violations"), type_="foreignkey")
        batch.alter_column("asset_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("topic")
        batch.drop_column("violation_id")
        batch.drop_column("kind")
    op.drop_index(op.f("ix_violations_branch_id"), table_name="violations")
    op.drop_index(op.f("ix_violations_asset_id"), table_name="violations")
    op.drop_index(op.f("ix_violations_tenant_id"), table_name="violations")
    op.drop_table("violations")
