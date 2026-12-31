"""Alembic migrations: schema matches the models, downgrades work, MVP data survives.

Every check runs on SQLite (unit) and on Postgres (integration: needs DATABASE_URL to point
at a Postgres server whose user may CREATE DATABASE; each test gets a throwaway database).
"""
from collections.abc import Iterator
from datetime import date

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

import app.models  # noqa: F401 - registers models on Base.metadata
from app.db import Base, fix_sqlite_transactions
from app.migrations import (
    BASELINE_REVISION,
    SchemaStateError,
    alembic_config,
    downgrade_to_base,
    reset_schema,
    upgrade_to_head,
)

HEAD_TABLES = {"alembic_version", "alerts", "assets", "audit_log", "branches", "cases",
               "companies", "legacy_renewal_jobs", "regions", "roles", "tasks",
               "template_steps", "tenants", "user_roles", "users", "workflow_templates",
               "documents", "portal_accounts", "robot_definitions", "robot_run_steps",
               "robot_runs", "agent_steps", "case_events", "notifications", "license_drafts",
               "license_imports", "case_triggers", "robot_clients", "case_settings",
               "masar_requests", "violations", "violation_runs", "job_runs", "robot_consoles"}


@pytest.fixture
def sqlite_engine(tmp_path) -> Iterator[Engine]:
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'mig.db'}"))
    yield eng
    eng.dispose()


BACKENDS = [
    pytest.param("sqlite_engine", id="sqlite"),
    pytest.param("pg_engine", id="postgres", marks=pytest.mark.integration),
]


def _diff(engine: Engine) -> list:
    with engine.connect() as c:
        return compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}),
                                Base.metadata)


def _insert_mvp_rows(engine: Engine) -> None:
    """Rows as the pre-v2 MVP wrote them (schema at 0001_baseline)."""
    with engine.begin() as c:
        c.execute(text("INSERT INTO companies (id, name) VALUES (1, 'Demo Retail')"))
        c.execute(text("INSERT INTO branches (id, company_id, code, name, city) "
                       "VALUES (1, 1, 'RYD-001', 'فرع العليا', 'الرياض')"))
        c.execute(text("INSERT INTO licenses (id, branch_id, type, number, expiry_date, status) "
                       "VALUES (1, 1, 'balady', 'B-1', :d, 'renewing')"),
                  {"d": date(2027, 1, 31)})
        c.execute(text("INSERT INTO alerts (id, license_id, level, message) "
                       "VALUES (1, 1, 'warn', 'تنبيه')"))
        c.execute(text("INSERT INTO renewal_jobs (id, license_id, status, log) "
                       "VALUES (1, 1, 'queued', '')"))


@pytest.mark.parametrize("backend", BACKENDS)
def test_upgrade_matches_models_and_downgrades(backend: str, request) -> None:
    engine = request.getfixturevalue(backend)
    upgrade_to_head(engine)
    assert set(inspect(engine).get_table_names()) == HEAD_TABLES
    assert _diff(engine) == []
    downgrade_to_base(engine)
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    upgrade_to_head(engine)
    assert _diff(engine) == []


@pytest.mark.parametrize("backend", BACKENDS)
def test_mvp_data_survives_upgrade(backend: str, request) -> None:
    engine = request.getfixturevalue(backend)
    with engine.begin() as c:
        command.upgrade(alembic_config(c), BASELINE_REVISION)
    _insert_mvp_rows(engine)

    upgrade_to_head(engine)

    with engine.connect() as c:
        asset = c.execute(text("SELECT tenant_id, kind, number, status FROM assets")).one()
        assert tuple(asset) == ("deraah", "balady", "B-1", "renewing")
        alert = c.execute(text("SELECT tenant_id, asset_id FROM alerts")).one()
        assert tuple(alert) == ("deraah", 1)
        job = c.execute(text(
            "SELECT tenant_id, license_id, status, new_expiry_date FROM legacy_renewal_jobs")).one()
        assert tuple(job) == ("deraah", 1, "queued", None)
        branch = c.execute(text("SELECT tenant_id, region_id FROM branches")).one()
        assert tuple(branch) == ("deraah", None)
        assert c.execute(text("SELECT id FROM tenants")).scalars().all() == ["deraah"]


def test_unversioned_mvp_database_is_adopted(sqlite_engine: Engine) -> None:
    """A SQLite DB made by the MVP's create_all (no alembic_version) keeps its data."""
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), BASELINE_REVISION)
    _insert_mvp_rows(sqlite_engine)
    with sqlite_engine.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))

    upgrade_to_head(sqlite_engine)

    with sqlite_engine.connect() as c:
        assert c.execute(text("SELECT kind FROM assets")).scalar_one() == "balady"


def test_duplicate_branch_codes_stop_the_upgrade_clearly(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), BASELINE_REVISION)
    _insert_mvp_rows(sqlite_engine)
    with sqlite_engine.begin() as c:
        c.execute(text("INSERT INTO branches (id, company_id, code, name) "
                       "VALUES (2, 1, 'RYD-001', 'مكرر')"))
    with pytest.raises(SchemaStateError, match="RYD-001"):
        upgrade_to_head(sqlite_engine)


def test_mvp_tables_plus_extras_are_refused(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), BASELINE_REVISION)
        c.execute(text("DROP TABLE alembic_version"))
        c.execute(text("CREATE TABLE tenants (id VARCHAR(64) PRIMARY KEY)"))
    with pytest.raises(SchemaStateError):
        upgrade_to_head(sqlite_engine)


@pytest.mark.integration
def test_postgres_constraint_names_follow_the_convention(pg_engine: Engine) -> None:
    """Renamed tables must not keep constraint names from their old table."""
    upgrade_to_head(pg_engine)
    insp = inspect(pg_engine)
    for table in Base.metadata.sorted_tables:
        expected_fks = {fk.name for fk in table.foreign_key_constraints}
        actual_fks = {fk["name"] for fk in insp.get_foreign_keys(table.name)}
        assert actual_fks == expected_fks, table.name
        assert insp.get_pk_constraint(table.name)["name"] == table.primary_key.name, table.name
    with pg_engine.connect() as c:
        seqs = set(c.execute(text(
            "SELECT relname FROM pg_class WHERE relkind = 'S'")).scalars())
    assert {"assets_id_seq", "legacy_renewal_jobs_id_seq"} <= seqs
    assert not seqs & {"licenses_id_seq", "renewal_jobs_id_seq"}


def test_unknown_unversioned_tables_are_refused(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        c.execute(text("CREATE TABLE something_else (id INTEGER PRIMARY KEY)"))
    with pytest.raises(SchemaStateError, match="migrations"):
        upgrade_to_head(sqlite_engine)


@pytest.mark.parametrize("backend", BACKENDS)
def test_reset_schema_rebuilds_from_migrations(backend: str, request) -> None:
    engine = request.getfixturevalue(backend)
    with engine.begin() as c:
        c.execute(text("CREATE TABLE leftover (id INTEGER PRIMARY KEY)"))
    reset_schema(engine)
    assert set(inspect(engine).get_table_names()) == HEAD_TABLES
    assert _diff(engine) == []


def test_cli_seed_reset_recovers_a_refused_database(sqlite_engine: Engine, monkeypatch) -> None:
    """--reset must not run the migrations first: they refuse this DB, reset rebuilds it."""
    from sqlalchemy.orm import sessionmaker
    from typer.testing import CliRunner

    import cli

    with sqlite_engine.begin() as c:
        c.execute(text("CREATE TABLE something_else (id INTEGER PRIMARY KEY)"))
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=sqlite_engine))
    monkeypatch.setattr(cli, "init_db", lambda: upgrade_to_head(sqlite_engine))

    refused = CliRunner().invoke(cli.cli, ["seed"])
    assert refused.exit_code == 1 and "migrations" in refused.output
    assert isinstance(refused.exception, SystemExit)

    result = CliRunner().invoke(cli.cli, ["seed", "--reset"])
    assert result.exit_code == 0, result.output
    assert set(inspect(sqlite_engine).get_table_names()) == HEAD_TABLES


def test_cli_init_reports_refused_database(monkeypatch) -> None:
    from typer.testing import CliRunner

    import cli

    def refuse() -> None:
        raise SchemaStateError("قاعدة بيانات غير معروفة")

    monkeypatch.setattr(cli, "init_db", refuse)
    result = CliRunner().invoke(cli.cli, ["init"])
    assert result.exit_code == 1 and "قاعدة بيانات غير معروفة" in result.output


@pytest.mark.parametrize("backend", BACKENDS)
def test_roles_are_seeded_and_audit_log_is_append_only(backend: str, request) -> None:
    from sqlalchemy.exc import DBAPIError

    engine = request.getfixturevalue(backend)
    upgrade_to_head(engine)
    with engine.connect() as c:
        roles = c.execute(text("SELECT key FROM roles WHERE tenant_id = 'deraah'")).scalars()
        assert len(set(roles)) == 8
    with engine.begin() as c:
        c.execute(text("INSERT INTO audit_log (tenant_id, actor, action, entity, at) "
                       "VALUES ('deraah', 'cli', 'user.create', 'user', CURRENT_TIMESTAMP)"))
    for stmt in ("UPDATE audit_log SET actor = 'someone-else'", "DELETE FROM audit_log"):
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as c:
                c.execute(text(stmt))
    if engine.dialect.name == "postgresql":
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as c:
                c.execute(text("TRUNCATE audit_log"))
    with engine.connect() as c:
        assert c.execute(text("SELECT actor FROM audit_log")).scalar_one() == "cli"


def test_duplicate_grants_stop_migration_0006(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0005_users_roles_audit")
        c.execute(text("INSERT INTO users (id, tenant_id, email, is_active, created_at) "
                       "VALUES (7, 'deraah', 'a@deraah.test', 1, CURRENT_TIMESTAMP)"))
        role = c.execute(text("SELECT id FROM roles WHERE key = 'viewer'")).scalar_one()
        for _ in range(2):
            c.execute(text("INSERT INTO user_roles (tenant_id, user_id, role_id, scope_type, "
                           "created_at) VALUES ('deraah', 7, :r, 'global', CURRENT_TIMESTAMP)"),
                      {"r": role})
        grant_ids = c.execute(
            text("SELECT id FROM user_roles WHERE user_id = 7 ORDER BY id")).scalars().all()
    assert len(grant_ids) == 2
    second_id = grant_ids[1]
    with pytest.raises(SchemaStateError, match=f"user 7 / grant {second_id}"):
        upgrade_to_head(sqlite_engine)


def test_savepoint_after_selects_does_not_commit_on_sqlite(sqlite_engine: Engine) -> None:
    """Without app.db.fix_sqlite_transactions, pysqlite turns the grant's savepoint into the
    outer transaction and RELEASE commits it: a failed request would keep the grant with no
    audit row. With it, the outer rollback removes both."""
    from sqlalchemy.orm import Session

    from app.models import AuditLog, User, UserRole
    from app.services import audit
    from app.services.users import create_user, grant_role

    upgrade_to_head(sqlite_engine)
    with Session(sqlite_engine) as s:
        uid = create_user(s, "deraah", "x@deraah.test", None, audit.CLI).id
        s.commit()
    with Session(sqlite_engine) as s:
        s.query(User).count()                      # only SELECTs before the savepoint
        grant_role(s, "deraah", uid, "viewer", "global", None, audit.CLI)
        s.rollback()                               # the request fails afterwards
    with Session(sqlite_engine) as s:
        assert s.query(UserRole).count() == 0
        assert [a.action for a in s.query(AuditLog)] == ["user.create"]


def test_0028_downgrade_refuses_while_violation_alerts_exist(sqlite_engine: Engine) -> None:
    """The downgrade never deletes violation alerts silently: it stops and says how."""
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0028_violations")
        c.execute(text("INSERT INTO alerts (tenant_id, kind, level, message) "
                       "VALUES ('deraah', 'violations_summary', 'info', 'x')"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="Nothing was changed"):
        command.downgrade(alembic_config(c), "0027_case_settings")
    with sqlite_engine.begin() as c:
        assert c.execute(text("SELECT COUNT(*) FROM alerts")).scalar_one() == 1
        c.execute(text("DELETE FROM alerts"))
        command.downgrade(alembic_config(c), "0027_case_settings")
        assert c.execute(text("SELECT COUNT(*) FROM alerts")).scalar_one() == 0


def test_0028_downgrade_refuses_while_violations_exist(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0028_violations")
        c.execute(text("INSERT INTO violations (tenant_id, violation_no, needs_review, "
                       "first_seen_at, last_seen_at) VALUES ('deraah', 'V-1', 0, "
                       "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="'violations': 1"):
        command.downgrade(alembic_config(c), "0027_case_settings")


def test_0029_downgrade_refuses_while_daily_job_alerts_exist(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0029_job_runs")
        for _ in range(2):      # the partial unique index: one per tenant and day
            try:
                with c.begin_nested():
                    c.execute(text("INSERT INTO alerts (tenant_id, kind, topic, level, "
                                   "message) VALUES ('deraah', 'daily_job', '2026-12-24', "
                                   "'critical', 'x')"))
            except Exception:  # noqa: BLE001 - the second insert must fail
                pass
        assert c.execute(text("SELECT COUNT(*) FROM alerts")).scalar_one() == 1
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="Nothing was changed"):
        command.downgrade(alembic_config(c), "0028_violations")
    with sqlite_engine.begin() as c:
        c.execute(text("DELETE FROM alerts"))
        c.execute(text("INSERT INTO job_runs (tenant_id, job) VALUES ('deraah', 'daily')"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="job run row"):
        command.downgrade(alembic_config(c), "0028_violations")
    with sqlite_engine.begin() as c:
        c.execute(text("DELETE FROM job_runs"))
        command.downgrade(alembic_config(c), "0028_violations")


def test_0030_downgrade_refuses_while_consoles_exist(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0030_robot_consoles")
        c.execute(text("INSERT INTO users (tenant_id, email, is_active, created_at) "
                       "VALUES ('deraah', 'pc@x.test', 1, '2026-12-24')"))
        uid = c.execute(text("SELECT id FROM users WHERE email = 'pc@x.test'")).scalar_one()
        c.execute(text("INSERT INTO robot_consoles (tenant_id, user_id, state, created_at) "
                       f"VALUES ('deraah', {uid}, 'idle', '2026-12-24')"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="Nothing was changed"):
        command.downgrade(alembic_config(c), "0029_job_runs")
    with sqlite_engine.begin() as c:
        c.execute(text("DELETE FROM robot_consoles"))
        command.downgrade(alembic_config(c), "0029_job_runs")


def test_0031_downgrade_refuses_while_a_staged_template_is_stored(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0031_renewal_stages")
        c.execute(text("INSERT INTO workflow_templates (tenant_id, kind, asset_kind, name, "
                       "version, is_active, created_at) VALUES ('deraah', 'balady_renewal', "
                       "'balady', 'x', 5, 1, '2026-12-27')"))
        tid = c.execute(text("SELECT id FROM workflow_templates")).scalar_one()
        c.execute(text("INSERT INTO template_steps (tenant_id, template_id, seq, key, name, "
                       "type, requires_evidence, stage, proof) VALUES ('deraah', "
                       f"{tid}, 1, 'submit_renewal', 'x', 'robot', 0, 3, "
                       "'[\"portal_request_no\"]')"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="1 staged template"):
        command.downgrade(alembic_config(c), "0030_robot_consoles")
    with sqlite_engine.begin() as c:
        cols = {col["name"] for col in inspect(c).get_columns("template_steps")}
        assert {"stage", "proof"} <= cols                       # nothing was changed
        c.execute(text("UPDATE template_steps SET stage = NULL, proof = NULL"))
        command.downgrade(alembic_config(c), "0030_robot_consoles")
        assert "stage" not in {col["name"] for col in inspect(c).get_columns("template_steps")}
        assert "portal_request_no" not in {col["name"]
                                           for col in inspect(c).get_columns("cases")}


VIOLATION_ROW = ("INSERT INTO violations (id, tenant_id, violation_no, needs_review, "
                 "first_seen_at, last_seen_at{more}) VALUES (1, 'deraah', 'V-1', 0, "
                 "'2026-12-31', '2026-12-31'{values})")


def _columns(c, table: str) -> set[str]:  # noqa: ANN001
    return {col["name"] for col in inspect(c).get_columns(table)}


def test_0032_downgrade_refuses_while_a_new_column_holds_a_value(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0032_violation_details")
        c.execute(text("INSERT INTO companies (tenant_id, name, cr_number) "
                       "VALUES ('deraah', 'x', '7000000000')"))
        c.execute(text(VIOLATION_ROW.format(more=", invoice_no", values=", 'INV-1'")))
    with sqlite_engine.begin() as c, pytest.raises(
            RuntimeError, match=r"1 violation\(s\).*1 company row"):
        command.downgrade(alembic_config(c), "0031_renewal_stages")
    with sqlite_engine.begin() as c:
        c.execute(text("UPDATE companies SET cr_number = NULL"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match=r"1 violation\(s\)"):
        command.downgrade(alembic_config(c), "0031_renewal_stages")
    with sqlite_engine.begin() as c:
        assert "cr_number" in _columns(c, "companies") and "invoice_no" in _columns(
            c, "violations")                                    # nothing was changed
        c.execute(text("UPDATE violations SET invoice_no = NULL"))
        command.downgrade(alembic_config(c), "0031_renewal_stages")
        assert "invoice_no" not in _columns(c, "violations")


def test_0033_moves_the_cr_and_refuses_to_downgrade_over_data(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0032_violation_details")
        c.execute(text("INSERT INTO companies (id, tenant_id, name, cr_number) "
                       "VALUES (7, 'deraah', 'x', '7000000000')"))
        c.execute(text(VIOLATION_ROW.format(more="", values="")))
        c.execute(text(
            "INSERT INTO audit_log (tenant_id, actor, action, entity, entity_id, after, at) "
            "VALUES ('deraah', 'robot_client:x', 'company.cr_number', 'company', '7', "
            "'{\"cr_number\": \"7000000000\", \"violation_id\": 1}', '2026-12-31')"))
        command.upgrade(alembic_config(c), "0033_violation_cases")
        assert c.execute(text("SELECT cr_number FROM violations")).scalar_one() == "7000000000"
        assert "cr_number" not in _columns(c, "companies")
        for trigger, by in (("unpaid_fine", "NULL"), ("objection", "1"), ("expiring", "NULL")):
            c.execute(text("INSERT INTO case_triggers (tenant_id, asset_kind, trigger, "
                           "template_key, enabled, updated_by, updated_at) VALUES ('deraah', "
                           f"'balady', '{trigger}', 'x', 1, {by}, '2026-12-31')"))
    with sqlite_engine.begin() as c, pytest.raises(
            RuntimeError, match=r"0 case\(s\).*1 case trigger\(s\).*1 violation\(s\)"):
        command.downgrade(alembic_config(c), "0032_violation_details")
    with sqlite_engine.begin() as c:
        assert "violation_id" in _columns(c, "cases")           # nothing was changed
        c.execute(text("UPDATE violations SET cr_number = NULL"))
        c.execute(text("UPDATE case_triggers SET updated_by = NULL"))
        command.downgrade(alembic_config(c), "0032_violation_details")
        assert "violation_id" not in _columns(c, "cases")
        assert "cr_number" in _columns(c, "companies")
        assert c.execute(text("SELECT trigger FROM case_triggers")).scalars().all() == [
            "expiring"]                                         # the untouched defaults go


def test_0033_upgrade_refuses_a_cr_with_no_source_violation(sqlite_engine: Engine) -> None:
    with sqlite_engine.begin() as c:
        command.upgrade(alembic_config(c), "0032_violation_details")
        c.execute(text("INSERT INTO companies (tenant_id, name, cr_number) "
                       "VALUES ('deraah', 'x', '7000000000')"))
    with sqlite_engine.begin() as c, pytest.raises(RuntimeError, match="1 company row"):
        command.upgrade(alembic_config(c), "0033_violation_cases")
    with sqlite_engine.begin() as c:
        assert c.execute(text("SELECT cr_number FROM companies")).scalars().all()[-1] == (
            "7000000000")                                       # nothing was changed
        assert "cr_number" not in _columns(c, "violations")
