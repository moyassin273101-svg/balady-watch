"""Backup paths, retention, the SHA-256 manifest, the secret-free log and the restore
guards (scripts/backup_core.py, backup_run.py, restore_run.py). No database, no network."""

from __future__ import annotations

import io
import json
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backup_core as core  # noqa: E402
import backup_crypto  # noqa: E402
import backup_run  # noqa: E402
import restore_run  # noqa: E402
from backup_pg import Pg, check_name  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 13, 9, 0, 0, tzinfo=UTC)


def _backup(root: Path, age_days: float, complete: bool = True, marker: bool = True) -> Path:
    folder = root / f"bw-{(NOW - timedelta(days=age_days)).strftime(core.STAMP)}"
    folder.mkdir(parents=True)
    if marker:
        (folder / core.MARKER).write_text("x")
    (folder / "db-balady.dump").write_bytes(b"dump" * 50)
    if complete:
        core.write_manifest(folder, {"created_utc": "x", "databases": {}})
    return folder


def test_the_backup_root_is_outside_the_repository(tmp_path: Path) -> None:
    assert core.backup_root({}, REPO, home=tmp_path) == (tmp_path / "BaladyWatchBackups").resolve()
    assert core.backup_root({"BACKUP_DIR": str(tmp_path / "b")}, REPO) == (tmp_path / "b").resolve()
    for inside in (REPO, REPO / "backups", REPO / "docs" / ".." / "x", REPO / "web" / "b"):
        with pytest.raises(core.BackupError, match="inside the repository"):
            core.backup_root({"BACKUP_DIR": str(inside)}, REPO)
    with pytest.raises(core.BackupError, match="absolute"):
        core.backup_root({"BACKUP_DIR": "backups"}, REPO)


def test_a_new_folder_is_named_by_utc_time_and_never_reused(tmp_path: Path) -> None:
    folder = core.new_folder(tmp_path, NOW)
    assert folder.name == "bw-20261213T090000Z" and (folder / core.MARKER).is_file()
    assert core.stamp_of(folder) == NOW and core.stamp_of(tmp_path / "bw-2026") is None
    assert core.stamp_of(tmp_path / "bw-20261340T990000Z") is None       # not a real date
    with pytest.raises(core.BackupError, match="already exists"):
        core.new_folder(tmp_path, NOW)


@pytest.mark.parametrize("raw", ["0", "-3", "abc", "1.5", "99999"])
def test_retention_days_must_be_a_sane_number(raw: str) -> None:
    with pytest.raises(core.BackupError):
        core.retention_days({"BACKUP_RETENTION_DAYS": raw})
    assert core.retention_days({}) == 14 and core.retention_days({"BACKUP_RETENTION_DAYS": "30"}) == 30


def test_retention_deletes_only_this_scripts_old_folders(tmp_path: Path) -> None:
    old, older = _backup(tmp_path, 15), _backup(tmp_path, 40)
    failed_old = _backup(tmp_path, 20, complete=False)
    recent, edge = _backup(tmp_path, 1), _backup(tmp_path, 13.9)
    no_marker = _backup(tmp_path, 50, marker=False)                # someone else's folder
    other = tmp_path / "family-photos"
    other.mkdir()
    (tmp_path / "bw-20200101T000000Z").write_text("a file, not a folder")
    assert core.prune(tmp_path, NOW, 14) == sorted(p.name for p in (old, older, failed_old))
    for kept in (recent, edge, no_marker, other, tmp_path / "bw-20200101T000000Z"):
        assert kept.exists(), kept
    assert core.prune(tmp_path, NOW, 14) == []


def test_retention_never_deletes_the_newest_complete_backup(tmp_path: Path) -> None:
    last_good = _backup(tmp_path, 90)
    newer_failed = _backup(tmp_path, 30, complete=False)
    assert core.prune(tmp_path, NOW, 14) == [newer_failed.name]
    assert last_good.exists() and core.latest(tmp_path) == last_good
    with pytest.raises(core.BackupError, match="no complete backup"):
        core.latest(tmp_path / "empty")


def test_retention_does_not_follow_a_link_out_of_the_root(tmp_path: Path) -> None:
    outside = _backup(tmp_path / "elsewhere", 60)
    root = tmp_path / "root"
    root.mkdir()
    try:
        (root / outside.name).symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need a privilege on this machine")
    assert core.prune(root, NOW, 14) == [] and outside.exists()


def test_the_manifest_catches_every_change(tmp_path: Path) -> None:
    folder = _backup(tmp_path, 0)
    manifest = core.read_manifest(folder)
    [entry] = manifest["files"]
    assert entry == {"name": "db-balady.dump", "bytes": 200, "sha256": core.sha256(folder / "db-balady.dump")}
    assert core.verify(folder) == []
    (folder / core.LOG).write_text("log")                          # not an artifact
    assert core.verify(folder) == []
    (folder / "db-balady.dump").write_bytes(b"dumq" * 50)           # same size, other bytes
    assert core.verify(folder) == ["db-balady.dump: SHA-256 differs from the manifest"]
    (folder / "db-balady.dump").write_bytes(b"short")
    assert core.verify(folder) == ["db-balady.dump: size differs from the manifest"]
    (folder / "db-balady.dump").unlink()
    (folder / "extra.dump").write_bytes(b"x")
    assert core.verify(folder) == ["db-balady.dump: missing", "extra.dump: not in the manifest"]
    (folder / core.MANIFEST).write_text("{not json")
    with pytest.raises(core.BackupError, match="no readable manifest"):
        core.verify(folder)
    (folder / core.MANIFEST).write_text(json.dumps({"format": 99}))
    with pytest.raises(core.BackupError, match="unknown manifest format"):
        core.read_manifest(folder)


def test_only_the_listed_env_keys_are_read(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("POSTGRES_USER=balady\nPOSTGRES_PASSWORD='pw-from-file'\nGEMINI_API_KEY=k\n"
                      "# S3_BUCKET=commented\nBACKUP_DIR=\nKC_ADMIN_PASSWORD=x\n")
    env = core.read_env(dotenv, {"POSTGRES_PASSWORD": "pw-from-env", "GEMINI_API_KEY": "k2",
                                 "BACKUP_RETENTION_DAYS": "7"})
    assert env == {"POSTGRES_USER": "balady", "POSTGRES_PASSWORD": "pw-from-env",
                   "BACKUP_RETENTION_DAYS": "7"}
    assert core.read_env(tmp_path / "missing", {}) == {}


def test_the_log_never_keeps_a_secret(tmp_path: Path) -> None:
    log = core.Log(secrets=("s3cr3t-pw", "", "abc", "AKIAEXAMPLEKEY"), echo=False)
    log.add("pg_dump: error: connection to postgresql://balady:s3cr3t-pw@127.0.0.1/x failed", NOW)
    log.add("S3 said AKIAEXAMPLEKEY is wrong; url postgresql+psycopg://u:other-pw@h/db", NOW)
    log.save(tmp_path)
    text = (tmp_path / core.LOG).read_text(encoding="utf-8")
    assert "s3cr3t-pw" not in text and "AKIAEXAMPLEKEY" not in text and "other-pw" not in text
    assert "2026-12-13T09:00:00Z pg_dump: error" in text and "abc" not in log.secrets[:1]


def test_database_names_and_the_client_url_are_checked() -> None:
    for bad in ("", "Balady", "x; drop database y", 'a"b', "a-b", "x" * 64):
        with pytest.raises(core.BackupError):
            check_name(bad)
    pg = Pg({"DATABASE_URL": "postgresql+psycopg://bob:p%40ss@db.internal:6543/shop"}, REPO, "client")
    assert (pg.user, pg.app_db, pg.child_env["PGPASSWORD"]) == ("bob", "shop", "p@ss")
    assert pg.connect == ["-h", "db.internal", "-p", "6543", "-U", "bob"] and pg.prefix == []
    assert "p@ss" not in " ".join(pg.connect)
    for env in ({}, {"DATABASE_URL": "sqlite:///x.db"}):
        with pytest.raises(core.BackupError, match="DATABASE_URL"):
            Pg(env, REPO, "client")
    with pytest.raises(core.BackupError, match="docker"):
        Pg({}, REPO, "ssh")
    docker = Pg({"POSTGRES_PASSWORD": "p w/1"}, REPO)
    assert docker.mode == "docker" and docker.prefix[:2] == ["docker", "compose"]
    with pytest.raises(core.BackupError, match="not a throwaway database of this run"):
        docker.url("balady_restore_check")                         # no check role yet
    docker.check_password = "p w/1"
    assert docker.url("balady_restore_check").endswith(
        "://bw_restore_check:p%20w%2F1@127.0.0.1:5432/balady_restore_check")
    for live in ("balady", "keycloak"):                            # never the server's user
        with pytest.raises(core.BackupError, match="not a throwaway"):
            docker.url(live)
        with pytest.raises(core.BackupError, match="not a throwaway"):
            docker.restore(live, REPO / "pyproject.toml")
    for name in ("balady", "keycloak", "restore_check_x", "balady_restore_checks"):
        with pytest.raises(core.BackupError, match="not a throwaway"):
            docker.recreate_throwaway(name)


def test_an_unencrypted_backup_is_refused(tmp_path: Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")    # no key on this "machine"
    root = tmp_path / "backups"
    with pytest.raises(core.BackupError, match="never written unencrypted"):
        backup_run.run({"BACKUP_DIR": str(root)}, echo=False)
    assert not root.exists()                                       # refused before any folder
    assert backup_crypto.from_env({}, REPO, allow_unencrypted=True).describe() == {"tool": "none"}
    with pytest.raises(core.BackupError, match="cannot read"):
        backup_crypto.for_manifest({"encryption": {"tool": "rot13"}}, {}, REPO)
    plain = {"encryption": {"tool": "none"}}                       # a manifest cannot say so
    with pytest.raises(core.BackupError, match="says it is not encrypted"):
        backup_crypto.for_manifest(plain, {}, REPO)
    assert backup_crypto.for_manifest(plain, {}, REPO, allow_unencrypted=True).name == "none"


def test_age_keys_are_public_recipients_or_files_outside_the_repository(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backup_crypto, "find_tool", lambda name="age": name)
    public = "age1" + "q" * 58
    assert backup_crypto.from_env({"BACKUP_AGE_RECIPIENTS": f"{public}, {public}"},
                                  REPO).recipients == [public, public]
    for bad in ("AGE-SECRET-KEY-1" + "Q" * 50, f"{public},not-a-key"):
        with pytest.raises(core.BackupError, match="never a private key"):
            backup_crypto.from_env({"BACKUP_AGE_RECIPIENTS": bad}, REPO)
    with pytest.raises(core.BackupError, match="inside the repository"):
        backup_crypto.from_env({"BACKUP_AGE_RECIPIENTS": str(REPO / "pyproject.toml")}, REPO)
    with pytest.raises(core.BackupError, match="does not exist"):
        backup_crypto.from_env({"BACKUP_AGE_RECIPIENTS": str(tmp_path / "none.txt")}, REPO)
    default = tmp_path / ".balady-watch" / "backup-recipients.txt"
    default.parent.mkdir()
    default.write_text(public + "\n")
    assert backup_crypto.from_env({}, REPO, home=tmp_path).recipients_file == default.resolve()
    manifest = {"encryption": {"tool": "age"}}
    with pytest.raises(core.BackupError, match="inside the repository"):
        backup_crypto.for_manifest(manifest, {"BACKUP_AGE_IDENTITY": str(REPO / "cli.py")}, REPO)
    with pytest.raises(core.BackupError, match="set BACKUP_AGE_IDENTITY"):
        backup_crypto.for_manifest(manifest, {}, REPO).decrypt(tmp_path / "x.age", tmp_path)


def _has_age() -> bool:
    try:
        return bool(backup_crypto.find_tool() and backup_crypto.find_tool("age-keygen"))
    except core.BackupError:
        return False


@pytest.mark.skipif(not _has_age(), reason="age is not installed on this machine")
def test_age_round_trip_and_the_key_is_never_replaced(tmp_path: Path) -> None:
    identity, recipients, public = backup_crypto.new_key(home=tmp_path)
    assert backup_crypto.RECIPIENT.match(public) and public in recipients.read_text()
    with pytest.raises(core.BackupError, match="already exists"):
        backup_crypto.new_key(home=tmp_path)
    clear = tmp_path / "db-x.dump"
    clear.write_bytes(b"personal data " * 100)
    cipher = backup_crypto.from_env({}, REPO, home=tmp_path)
    sealed = cipher.encrypt(clear)
    assert sealed.name == "db-x.dump.age" and not clear.exists()
    assert b"personal data" not in sealed.read_bytes()
    assert cipher.describe()["tool"] == "age" and cipher.describe()["recipients"] == 1
    work = tmp_path / "work"
    work.mkdir()
    reader = backup_crypto.for_manifest({"encryption": {"tool": "age"}},
                                        {"BACKUP_AGE_IDENTITY": str(identity)}, REPO)
    assert reader.decrypt(sealed, work).read_bytes() == b"personal data " * 100
    other, _, _ = backup_crypto.new_key(home=tmp_path / "someone-else")
    wrong = backup_crypto.for_manifest({"encryption": {"tool": "age"}},
                                       {"BACKUP_AGE_IDENTITY": str(other)}, REPO)
    with pytest.raises(core.BackupError, match="age failed"):
        wrong.decrypt(sealed, work)


def test_a_private_key_beside_the_backups_is_a_warning_not_a_failure(tmp_path: Path) -> None:
    assert backup_crypto.identity_warnings({}, home=tmp_path) == []
    default = tmp_path / backup_crypto.KEY_DIR / backup_crypto.IDENTITY_FILE
    default.parent.mkdir()
    default.write_text("not a real key\n", encoding="utf-8")
    elsewhere = tmp_path / "usb" / "key.txt"
    elsewhere.parent.mkdir()
    elsewhere.write_text("not a real key\n", encoding="utf-8")
    one = backup_crypto.identity_warnings({}, home=tmp_path)
    assert len(one) == 1 and one[0].startswith("WARNING") and str(default) in one[0]
    assert "not a real key" not in one[0]                       # looked for, never opened
    env = {"BACKUP_AGE_IDENTITY": str(elsewhere)}
    assert len(backup_crypto.identity_warnings(env, home=tmp_path)) == 2
    env = {"BACKUP_AGE_IDENTITY": str(tmp_path / "unplugged" / "key.txt")}
    assert len(backup_crypto.identity_warnings(env, home=tmp_path)) == 1


def test_a_failed_backup_leaves_a_log_and_no_partial_dump(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def dump(self: Pg, db: str, dest: Path) -> None:
        dest.write_bytes(b"half a dump")
        raise core.BackupError("pg_dump failed: password hunter2 rejected")
    monkeypatch.setattr(Pg, "exists", lambda self, db: True)
    monkeypatch.setattr(Pg, "counts", lambda self, db: {"cases": 3})
    monkeypatch.setattr(Pg, "version", lambda self: "pg_dump 16")
    monkeypatch.setattr(Pg, "check_versions", lambda self: None)
    monkeypatch.setattr(Pg, "dump", dump)
    env = {"BACKUP_DIR": str(tmp_path), "POSTGRES_PASSWORD": "hunter2"}
    with pytest.raises(core.BackupError, match=r"password \*\*\* rejected"):
        backup_run.run(env, skip_s3=True, allow_unencrypted=True, now=NOW, echo=False)
    [folder] = tmp_path.iterdir()
    assert sorted(p.name for p in folder.iterdir()) == [core.MARKER, core.FAILED, core.LOG]
    assert "hunter2" not in (folder / core.LOG).read_text() + (folder / core.FAILED).read_text()
    assert not core.is_complete(folder) and core.backups(tmp_path) == [folder]
    with pytest.raises(core.BackupError, match="must include the app database"):
        backup_run.run({**env, "BACKUP_DATABASES": "keycloak"}, allow_unencrypted=True, echo=False)
    assert not (tmp_path / core.LEDGER).exists()                   # only finished backups


def test_an_interrupted_backup_leaves_no_dump_and_old_leftovers_are_swept(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def dump(self: Pg, db: str, dest: Path) -> None:
        dest.write_bytes(b"x" * 500)
        if db == "keycloak":
            raise KeyboardInterrupt                                # Ctrl+C in the second dump
    for name, value in (("exists", lambda self, db: True), ("counts", lambda self, db: {}),
                        ("version", lambda self: "pg_dump 16"), ("dump", dump),
                        ("check_versions", lambda self: None), ("size", lambda self, db: 1),
                        ("revision", lambda self, db: None)):
        monkeypatch.setattr(Pg, name, value)
    killed = _backup(tmp_path, 1, complete=False)                  # a run that was killed
    good = _backup(tmp_path, 2)
    with pytest.raises(KeyboardInterrupt):
        backup_run.run({"BACKUP_DIR": str(tmp_path)}, skip_s3=True, allow_unencrypted=True,
                       now=NOW, echo=False)
    folder = tmp_path / "bw-20261213T090000Z"
    assert sorted(p.name for p in folder.iterdir()) == [core.MARKER, core.FAILED, core.LOG]
    assert core.artifacts(killed) == [] and len(core.artifacts(good)) == 1
    assert "removed 1 leftover" in (folder / core.LOG).read_text()


def test_the_ledger_tells_a_changed_manifest_from_an_unknown_backup(tmp_path: Path) -> None:
    root, elsewhere = tmp_path / "root", tmp_path / "usb"
    folder = _backup(root, 0)
    assert core.ledger_known(root, folder) is False                # not recorded yet
    core.ledger_add(root, folder)
    assert core.ledger_known(root, folder) is True
    copy = _backup(elsewhere, 0)                                   # same name, on a disk
    assert core.ledger_known(root, copy) is True                   # identical manifest
    manifest = core.read_manifest(copy)
    manifest["databases"] = {"postgres": {}}
    (copy / core.MANIFEST).write_text(json.dumps(manifest))
    with pytest.raises(core.BackupError, match="changed after it was made"):
        core.ledger_known(root, copy)
    assert core.ledger_known(root, _backup(elsewhere, 5)) is False  # made by another machine
    assert core.backups(root) == [folder] and core.prune(root, NOW, 14) == []


def test_the_manifest_cannot_choose_other_databases_or_another_bucket() -> None:
    pg, env = Pg({}, REPO), {"S3_BUCKET": "documents"}
    good = {"app_database": "balady", "databases": {"balady": {}, "keycloak": {}},
            "s3": {"bucket": "documents"}}
    assert restore_run.check_targets(good, env, pg) == [
        "database balady", "database keycloak", "bucket documents"]
    assert restore_run.check_targets({**good, "s3": None}, env, pg)[-1] == "database keycloak"
    for bad in ({**good, "databases": {"balady": {}, "keycloak": {}, "postgres": {}}},
                {**good, "databases": {"balady": {}, "temporal": {}}},
                {**good, "app_database": "keycloak"}, {**good, "databases": {}}):
        with pytest.raises(core.BackupError, match="this environment backs up balady, keycloak"):
            restore_run.check_targets(bad, env, pg)
    with pytest.raises(core.BackupError, match="this environment's bucket is documents"):
        restore_run.check_targets({**good, "s3": {"bucket": "langfuse"}}, env, pg)


def test_row_counts_are_compared_with_the_recorded_range() -> None:
    expected = {"cases": [13, 13], "tasks": [46, 48], "gone": [1, 1]}
    assert restore_run.count_problems({"cases": [13, 13]}, {"cases": 13}) == []
    assert restore_run.count_problems(expected, {"cases": 12, "tasks": 47, "new": 0}) == [
        "table gone is missing", "table new is not in the manifest",
        "table cases: 12 rows, the backup recorded 13"]
    assert "recorded 46 to 48" in restore_run.count_problems(expected, {**dict.fromkeys(expected, 1),
                                                                        "tasks": 49})[1]


def _tar(path: Path, members: dict[str, bytes], link: str = "") -> Path:
    with tarfile.open(path, "w") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if link:
            info = tarfile.TarInfo(link)
            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(info)
    return path


def test_the_object_archive_must_match_and_hold_plain_objects_only(tmp_path: Path) -> None:
    good = _tar(tmp_path / "s3.tar", {"t/1/a.pdf": b"12345", "t/1/b.png": b"678"})
    assert restore_run.archive_problems(good, {"objects": 2, "bytes": 8}) == []
    assert "recorded 3 / 8" in restore_run.archive_problems(good, {"objects": 3, "bytes": 8})[0]
    for name, members, link in (("up.tar", {"../../evil": b"x"}, ""), ("abs.tar", {"/etc/x": b"x"}, ""),
                                ("link.tar", {"a": b"x"}, "l")):
        [problem] = restore_run.archive_problems(_tar(tmp_path / name, members, link),
                                                 {"objects": 1, "bytes": 1})
        assert "not a plain object" in problem


def test_a_live_restore_needs_a_person_and_is_refused_in_production(tmp_path: Path) -> None:
    folder = tmp_path / "bw-20261213T090000Z"
    with pytest.raises(core.BackupError, match="APP_ENV=production"):
        restore_run.confirm_live(folder, {"APP_ENV": " Production "}, lambda _: "yes", [], True)
    with pytest.raises(core.BackupError, match="person at a terminal"):
        restore_run.confirm_live(folder, {}, None, [], True)       # pytest: no terminal
    for wrong in ("", "yes", "y", "restore over live", f"restore {folder.name} over live!"):
        with pytest.raises(core.BackupError, match="not confirmed"):
            restore_run.confirm_live(folder, {}, lambda _, answer=wrong: answer, [], True)
    asked: list[str] = []
    def ask(prompt: str) -> str:
        asked.append(prompt)
        return f"restore {folder.name} over live"
    restore_run.confirm_live(folder, {}, ask, ["database balady", "bucket documents"], True)
    assert "database balady, bucket documents" in asked[0] and "WARNING" not in asked[0]
    folder.mkdir()
    (folder / core.MANIFEST).write_text("{}")
    restore_run.confirm_live(folder, {}, ask, ["database balady"], False)
    assert "no record of this backup" in asked[1] and core.sha256(folder / core.MANIFEST) in asked[1]


def test_restore_refuses_a_folder_that_is_not_a_verified_backup(tmp_path: Path) -> None:
    with pytest.raises(core.BackupError, match="not a backup folder"):
        restore_run.run({"BACKUP_DIR": str(tmp_path)}, source=str(tmp_path), echo=False)
    folder = _backup(tmp_path, 0)
    (folder / "db-balady.dump").write_bytes(b"tampered" * 25)
    with pytest.raises(core.BackupError, match="does not match its manifest"):
        restore_run.run({"BACKUP_DIR": str(tmp_path)}, echo=False)


def test_backups_are_ignored_by_git_and_the_scripts_stop_nothing() -> None:
    ignore = (REPO / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("BaladyWatchBackups/", "bw-*/", "*.dump", "*.age"):
        assert pattern in ignore.split(), pattern
    for script in ("backup_run.py", "backup_pg.py", "restore_run.py", "backup.ps1", "restore.ps1"):
        text = (REPO / "scripts" / script).read_text(encoding="utf-8")
        for verb in ('"down"', '"stop"', '"restart"', '"rm"', "down -v", "volume rm",
                     "infra.ps1 reset", "infra.ps1 down", "DROP SCHEMA", "TRUNCATE"):
            assert verb not in text, (script, verb)


@pytest.mark.parametrize(("client", "server", "ok"), [
    ("pg_dump (PostgreSQL) 16.16", "160016", True), ("pg_dump (PostgreSQL) 16.4", "160009", True),
    ("pg_dump (PostgreSQL) 17.2", "160016", False), ("pg_dump (PostgreSQL) 15.8", "160016", False),
    ("pg_dump (PostgreSQL) 16.16 (Ubuntu 16.16-1.pgdg26.04+1)", "160016", True),
    ("pg_dump (PostgreSQL) 17.2 (Ubuntu 17.2-1.pgdg26.04+1)", "160016", False),
    ("pg_dump (PostgreSQL) 18beta1", "160016", False), ("16.16", "160016", False),
    ("", "160016", False)])
def test_a_pg_dump_of_another_major_version_is_refused(
        monkeypatch: pytest.MonkeyPatch, client: str, server: str, ok: bool) -> None:
    monkeypatch.setattr(Pg, "version", lambda self: client)
    monkeypatch.setattr(Pg, "query", lambda self, db, sql: [[server]])
    pg = Pg({}, REPO)
    if ok:
        pg.check_versions()
    else:
        with pytest.raises(core.BackupError, match="same major version"):
            pg.check_versions()
