"""Backup -> restore into a throwaway database on real Postgres (integration): row counts
equal, migration head equal, API smoke on the restored database.

Needs DATABASE_URL (a Postgres server whose user may CREATE DATABASE) and pg_dump /
pg_restore: from PATH (CI), or inside the compose `postgres` container (local Windows)."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backup_core as core  # noqa: E402
import backup_crypto  # noqa: E402
import backup_run  # noqa: E402
import restore_run  # noqa: E402
from backup_pg import Pg  # noqa: E402

from app.migrations import upgrade_to_head  # noqa: E402
from app.models import Branch, Company, Tenant  # noqa: E402

pytestmark = pytest.mark.integration
ROWS = {"tenants": 1, "companies": 3, "branches": 7}


def _mode() -> str:
    """The compose container's own pg_dump when the local stack runs (always the server's
    version); otherwise the client tools on PATH (CI: a Postgres service, no compose)."""
    compose = ["docker", "ps", "-q", "--filter", "name=^balady-watch-postgres-"]
    try:
        running = subprocess.run(compose, capture_output=True, text=True, timeout=30,
                                 check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        running = ""
    return "docker" if running else "client"


@pytest.fixture
def source(pg_engine: Engine, tmp_path: Path) -> dict[str, str]:
    """A migrated database with known rows, and the settings that back it up."""
    upgrade_to_head(pg_engine)
    with Session(pg_engine) as session:
        session.merge(Tenant(id="t-backup", name="Backup test"))
        session.flush()
        companies = [Company(tenant_id="t-backup", name=f"Company {n}")
                     for n in range(ROWS["companies"])]
        session.add_all(companies)
        session.flush()
        session.add_all(Branch(tenant_id="t-backup", company_id=companies[0].id,
                               code=f"BK-{n:03d}", name=f"فرع {n}", city="الرياض")
                        for n in range(ROWS["branches"]))
        session.commit()
    url = pg_engine.url.render_as_string(hide_password=False)
    mode = os.getenv("BACKUP_PG_MODE") or _mode()
    try:                                  # encrypted like a real backup; CI installs age
        identity, recipients, _ = backup_crypto.new_key(home=tmp_path / "keys")
        keys = {"BACKUP_AGE_RECIPIENTS": str(recipients), "BACKUP_AGE_IDENTITY": str(identity)}
    except core.BackupError:
        if os.getenv("CI"):
            raise
        keys = {"PLAIN": "1"}
    return {**keys, "DATABASE_URL": url, "POSTGRES_DB": pg_engine.url.database,
            "POSTGRES_USER": pg_engine.url.username or "balady",
            "POSTGRES_PASSWORD": pg_engine.url.password or "",
            "BACKUP_DATABASES": pg_engine.url.database, "BACKUP_DIR": str(tmp_path / "backups"),
            "BACKUP_PG_MODE": mode}


def test_backup_then_restore_check(source: dict[str, str], pg_engine: Engine,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    folder = backup_run.run(source, skip_s3=True, allow_unencrypted="PLAIN" in source, echo=False,
                            now=datetime.now(UTC))
    manifest = core.read_manifest(folder)
    name = pg_engine.url.database
    part = manifest["databases"][name]
    assert core.verify(folder) == [] and manifest["s3"] is None
    if "PLAIN" not in source:
        assert manifest["encryption"]["tool"] == "age" and part["file"].endswith(".dump.age")
        assert b"PGDMP" not in (folder / part["file"]).read_bytes()[:200]
    assert part["revision"] == restore_run.code_heads()            # the migration head
    for table, rows in ROWS.items():
        assert part["rows"][table][0] >= rows, table
    log = (folder / core.LOG).read_text(encoding="utf-8")
    assert source["POSTGRES_PASSWORD"] not in log or not source["POSTGRES_PASSWORD"]
    assert "complete:" in log and "://" not in log

    monkeypatch.setenv("DATABASE_URL", source["DATABASE_URL"])      # the smoke's other settings
    pg, check_db = Pg(source, restore_run.REPO), f"{name}_restore_check"
    try:
        assert restore_run.run(source, source=str(folder), keep=True, echo=False,
                               allow_unencrypted="PLAIN" in source) == folder
        rights = pg.query(name, "select rolsuper, rolcreatedb, rolcreaterole from pg_roles "
                                "where rolname = 'bw_restore_check'")
        assert rights == [["f", "f", "f"]]                          # the dump ran as this role
        restored = pg.counts(check_db)
        assert restored == {t: r[0] for t, r in part["rows"].items()}   # every table, equal
        assert restored == pg.counts(name)
        assert pg.revision(check_db) == part["revision"] == pg.revision(name)
        with pg_engine.connect() as c:                              # the source is untouched
            assert c.execute(text("select count(*) from branches")).scalar() == ROWS["branches"]
    finally:
        pg.drop_throwaway(check_db)
    assert not pg.exists(check_db)


def test_a_restore_that_differs_from_the_manifest_fails(source: dict[str, str],
                                                       pg_engine: Engine) -> None:
    folder = backup_run.run(source, skip_s3=True, allow_unencrypted="PLAIN" in source, echo=False)
    manifest = core.read_manifest(folder)
    name = pg_engine.url.database
    manifest["databases"][name]["rows"]["branches"] = [99, 99]     # the backup "had" 99
    (folder / core.MANIFEST).write_text(__import__("json").dumps(manifest), encoding="utf-8")
    plain = {"allow_unencrypted": "PLAIN" in source}
    with pytest.raises(core.BackupError, match="changed after it was made"):   # the ledger
        restore_run.run(source, source=str(folder), run_smoke=False, echo=False, **plain)
    (folder.parent / core.LEDGER).unlink()                         # as on another machine
    with pytest.raises(core.BackupError, match="branches: 7 rows, the backup recorded 99"):
        restore_run.run(source, source=str(folder), run_smoke=False, echo=False, **plain)
    pg = Pg(source, restore_run.REPO)
    assert not pg.exists(f"{name}_restore_check")                   # cleaned up, role too
    assert pg.query(name, "select 1 from pg_roles where rolname = 'bw_restore_check'") == []


def test_a_live_restore_replaces_the_data_after_the_typed_confirmation(
        source: dict[str, str], pg_engine: Engine) -> None:
    """--target live, here against the test's own database: rows deleted after the backup
    come back, and without the confirmation nothing changes."""
    folder = backup_run.run(source, skip_s3=True, allow_unencrypted="PLAIN" in source, echo=False)
    with pg_engine.begin() as c:
        c.execute(text("delete from branches"))
    pg_engine.dispose()
    with pytest.raises(core.BackupError, match="not confirmed"):
        restore_run.run(source, source=str(folder), target="live", run_smoke=False,
                        echo=False, ask=lambda _: "yes", allow_unencrypted="PLAIN" in source)
    with pg_engine.connect() as c:
        assert c.execute(text("select count(*) from branches")).scalar() == 0
    pg_engine.dispose()
    restore_run.run(source, source=str(folder), target="live", run_smoke=False, echo=False,
                    ask=lambda _: f"restore {folder.name} over live",
                    allow_unencrypted="PLAIN" in source)
    with pg_engine.connect() as c:
        assert c.execute(text("select count(*) from branches")).scalar() == ROWS["branches"]
    assert make_url(source["DATABASE_URL"]).database == pg_engine.url.database
