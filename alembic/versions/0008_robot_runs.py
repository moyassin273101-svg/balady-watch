"""portal accounts, robot definitions, robot runs and their steps, case documents

Revision ID: 0008_robot_runs
Revises: 0007_cases
Create Date: 2026-12-07

DESIGN.md §9 (P2.2, RPA Bridge). The portal account lock (one ready/running run per account)
and one unfinished run per task are partial unique indexes. Value lists are frozen copies of
app.models.robots at this revision. Accounts and robot definitions are written by
app.services.robots.ensure_robot_setup(), not by this migration.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_robot_runs"
down_revision: str | None = "0007_cases"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROBOT_ACTIONS = ("submit_renewal", "check_status", "verify_payment", "download_license")
ROBOT_MODES = ("attended", "unattended")
ROBOT_PROVIDERS = ("uipath", "mock")
RUN_STATUSES = ("queued", "ready", "running", "done", "failed", "expired", "cancelled")
LOCK_STATUSES = ("ready", "running")
ACTIVE_RUN_STATUSES = ("queued", "ready", "running")
STEP_STATUSES = ("queued", "running", "success", "failed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table('robot_definitions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('display_name_ar', sa.String(), nullable=False),
    sa.Column('uipath_process_name', sa.String(length=128), nullable=False),
    sa.Column('action', sa.String(length=32), nullable=False),
    sa.Column('mode', sa.String(length=16), nullable=False),
    sa.Column('provider', sa.String(length=16), nullable=False),
    sa.Column('step_key', sa.String(length=64), nullable=False),
    sa.Column('account_key', sa.String(length=64), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('tenant_id', sa.String(length=64), nullable=False),
    sa.CheckConstraint(_in("action", ROBOT_ACTIONS), name=op.f('ck_robot_definitions_action')),
    sa.CheckConstraint(_in("mode", ROBOT_MODES), name=op.f('ck_robot_definitions_mode')),
    sa.CheckConstraint(_in("provider", ROBOT_PROVIDERS), name=op.f('ck_robot_definitions_provider')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_robot_definitions_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_robot_definitions')),
    sa.UniqueConstraint('tenant_id', 'key', name='uq_robot_definitions_tenant_id_key')
    )
    op.create_index(op.f('ix_robot_definitions_tenant_id'), 'robot_definitions', ['tenant_id'], unique=False)

    op.create_table('portal_accounts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('display_name_ar', sa.String(), nullable=False),
    sa.Column('portal', sa.String(length=32), nullable=False),
    sa.Column('credential_asset', sa.String(length=128), nullable=False),
    sa.Column('nafath_owner_user_id', sa.Integer(), nullable=True),
    sa.Column('robot_operator_user_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('tenant_id', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['nafath_owner_user_id'], ['users.id'], name=op.f('fk_portal_accounts_nafath_owner_user_id_users')),
    sa.ForeignKeyConstraint(['robot_operator_user_id'], ['users.id'], name=op.f('fk_portal_accounts_robot_operator_user_id_users')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_portal_accounts_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_portal_accounts')),
    sa.UniqueConstraint('tenant_id', 'key', name='uq_portal_accounts_tenant_id_key')
    )
    op.create_index(op.f('ix_portal_accounts_tenant_id'), 'portal_accounts', ['tenant_id'], unique=False)

    op.create_table('robot_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('task_id', sa.Integer(), nullable=False),
    sa.Column('robot_definition_id', sa.Integer(), nullable=False),
    sa.Column('portal_account_id', sa.Integer(), nullable=False),
    sa.Column('action', sa.String(length=32), nullable=False),
    sa.Column('mode', sa.String(length=16), nullable=False),
    sa.Column('provider', sa.String(length=16), nullable=False),
    sa.Column('requested_by', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('callback_token_hash', sa.String(length=64), nullable=True),
    sa.Column('launch_token_hash', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('ready_at', sa.DateTime(), nullable=True),
    sa.Column('launched_at', sa.DateTime(), nullable=True),
    sa.Column('started_at', sa.DateTime(), nullable=True),
    sa.Column('finished_at', sa.DateTime(), nullable=True),
    sa.Column('last_callback_at', sa.DateTime(), nullable=True),
    sa.Column('last_heartbeat_at', sa.DateTime(), nullable=True),
    sa.Column('orchestrator_ref', sa.String(length=128), nullable=True),
    sa.Column('result_json', sa.JSON(), nullable=True),
    sa.Column('error_code', sa.String(length=32), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('tenant_id', sa.String(length=64), nullable=False),
    sa.CheckConstraint(_in("action", ROBOT_ACTIONS), name=op.f('ck_robot_runs_action')),
    sa.CheckConstraint(_in("status", RUN_STATUSES), name=op.f('ck_robot_runs_status')),
    sa.CheckConstraint(_in("mode", ROBOT_MODES), name=op.f('ck_robot_runs_mode')),
    sa.CheckConstraint(_in("provider", ROBOT_PROVIDERS), name=op.f('ck_robot_runs_provider')),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_robot_runs_case_id_cases')),
    sa.ForeignKeyConstraint(['portal_account_id'], ['portal_accounts.id'], name=op.f('fk_robot_runs_portal_account_id_portal_accounts')),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], name=op.f('fk_robot_runs_requested_by_users')),
    sa.ForeignKeyConstraint(['robot_definition_id'], ['robot_definitions.id'], name=op.f('fk_robot_runs_robot_definition_id_robot_definitions')),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], name=op.f('fk_robot_runs_task_id_tasks')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_robot_runs_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_robot_runs'))
    )
    op.create_index('ix_robot_runs_account_status', 'robot_runs', ['portal_account_id', 'status', 'id'], unique=False)
    op.create_index(op.f('ix_robot_runs_case_id'), 'robot_runs', ['case_id'], unique=False)
    op.create_index(op.f('ix_robot_runs_task_id'), 'robot_runs', ['task_id'], unique=False)
    op.create_index(op.f('ix_robot_runs_tenant_id'), 'robot_runs', ['tenant_id'], unique=False)
    op.create_index('uq_robot_runs_account_lock', 'robot_runs', ['portal_account_id'], unique=True, sqlite_where=sa.text(_in("status", LOCK_STATUSES)), postgresql_where=sa.text(_in("status", LOCK_STATUSES)))
    op.create_index('uq_robot_runs_active_task', 'robot_runs', ['task_id'], unique=True, sqlite_where=sa.text(_in("status", ACTIVE_RUN_STATUSES)), postgresql_where=sa.text(_in("status", ACTIVE_RUN_STATUSES)))

    op.create_table('documents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('s3_key', sa.String(length=512), nullable=False),
    sa.Column('filename', sa.String(length=255), nullable=False),
    sa.Column('content_type', sa.String(length=128), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.Column('uploaded_by', sa.Integer(), nullable=True),
    sa.Column('robot_run_id', sa.Integer(), nullable=True),
    sa.Column('uploaded_at', sa.DateTime(), nullable=False),
    sa.Column('extracted_json', sa.JSON(), nullable=True),
    sa.Column('tenant_id', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], name=op.f('fk_documents_case_id_cases')),
    sa.ForeignKeyConstraint(['robot_run_id'], ['robot_runs.id'], name=op.f('fk_documents_robot_run_id_robot_runs')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_documents_tenant_id_tenants')),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name=op.f('fk_documents_uploaded_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents'))
    )
    op.create_index(op.f('ix_documents_case_id'), 'documents', ['case_id'], unique=False)
    op.create_index(op.f('ix_documents_tenant_id'), 'documents', ['tenant_id'], unique=False)

    op.create_table('robot_run_steps',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('screenshot_key', sa.String(length=512), nullable=True),
    sa.Column('message', sa.Text(), nullable=True),
    sa.Column('data', sa.JSON(), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.Column('tenant_id', sa.String(length=64), nullable=False),
    sa.CheckConstraint(_in("status", STEP_STATUSES), name=op.f('ck_robot_run_steps_status')),
    sa.ForeignKeyConstraint(['run_id'], ['robot_runs.id'], name=op.f('fk_robot_run_steps_run_id_robot_runs')),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_robot_run_steps_tenant_id_tenants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_robot_run_steps')),
    sa.UniqueConstraint('run_id', 'seq', name='uq_robot_run_steps_run_id_seq')
    )
    op.create_index(op.f('ix_robot_run_steps_run_id'), 'robot_run_steps', ['run_id'], unique=False)
    op.create_index(op.f('ix_robot_run_steps_tenant_id'), 'robot_run_steps', ['tenant_id'], unique=False)


def downgrade() -> None:
    # Indexes go with their tables.
    for table in ("robot_run_steps", "documents", "robot_runs", "portal_accounts",
                  "robot_definitions"):
        op.drop_table(table)
