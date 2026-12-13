"""Restore a backup, by default into THROWAWAY databases to prove it works
(docs/RECOVERY.md). Called by scripts/restore.ps1.

    python scripts/restore_run.py                       check the newest backup
    python scripts/restore_run.py --from <folder>       check that backup
    python scripts/restore_run.py --target live         replace the live data (asks)

check (default): verify the manifest (every file, size and SHA-256), decrypt into a private
work folder in this machine's temp directory, restore each database into `<name>_restore_check`, compare
every table's row count with the manifest and the Alembic revision with the manifest and
with this code's head, read the object archive, run the API smoke against the restored app
database, then drop the throwaway databases and the work folder. The live data is not
touched.

live: the same checks first, then the live databases are replaced and the objects uploaded.
Refused when APP_ENV=production, without a terminal, or without the typed confirmation.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup_core as core  # noqa: E402
import backup_crypto  # noqa: E402
from backup_pg import THROWAWAY_SUFFIX, Pg  # noqa: E402
from backup_run import databases, s3_client  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
WORK = "bw-restore-"


def code_heads() -> str:
    """The Alembic head(s) of this checkout."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    config = Config(str(REPO / "alembic.ini"))
    config.set_main_option("script_location", str(REPO / "alembic"))
    return ",".join(sorted(ScriptDirectory.from_config(config).get_heads()))


def count_problems(expected: dict[str, list[int]], actual: dict[str, int]) -> list[str]:
    """Tables whose restored row count is outside the range the backup recorded."""
    problems = [f"table {t} is missing" for t in expected if t not in actual]
    problems += [f"table {t} is not in the manifest" for t in actual if t not in expected]
    problems += [f"table {t}: {actual[t]} rows, the backup recorded {low}"
                 + ("" if low == high else f" to {high}")
                 for t, (low, high) in expected.items()
                 if t in actual and not low <= actual[t] <= high]
    return problems


def archive_problems(path: Path, expected: dict) -> list[str]:
    """The object archive holds what the manifest says, under safe names only."""
    count = size = 0
    with tarfile.open(path, "r") as tar:
        for member in tar:
            parts = member.name.replace("\\", "/").split("/")
            if not member.isfile() or not parts[0] or ".." in parts:      # link, absolute, ../
                return [f"{path.name}: an entry is not a plain object"]
            count, size = count + 1, size + member.size
    if (count, size) != (expected["objects"], expected["bytes"]):
        return [f"{path.name}: {count} objects / {size} bytes, the backup recorded "
                f"{expected['objects']} / {expected['bytes']}"]
    return []


def smoke(url: str) -> str:
    """Run scripts/restore_smoke.py against the restored app database; returns its counts."""
    env = {**os.environ, "DATABASE_URL": url}
    done = subprocess.run([sys.executable, str(REPO / "scripts/restore_smoke.py")],  # noqa: S603
                          env=env, capture_output=True, text=True, timeout=300, check=False)
    if done.returncode != 0:
        tail = " | ".join(done.stderr.strip().splitlines()[-3:])[:400]
        raise core.BackupError(f"API smoke failed on the restored database: {tail}")
    return done.stdout.strip().splitlines()[-1]


def check_database(pg: Pg, name: str, part: dict, dump: Path, log: core.Log, *,
                   is_app: bool, run_smoke: bool) -> None:
    """Restore one dump into `<name>_restore_check` and compare it with the manifest.
    Everything here runs as the unprivileged check role (backup_pg.CHECK_ROLE)."""
    started, target = time.monotonic(), f"{name}{THROWAWAY_SUFFIX}"
    pg.recreate_throwaway(target)
    pg.restore(target, dump)
    problems = count_problems({t: list(r) for t, r in part["rows"].items()},
                              pg.counts(target, sandbox=True))
    revision = pg.revision(target, sandbox=True)
    if revision != part.get("revision"):
        problems.append(f"Alembic revision {revision}, the backup recorded {part.get('revision')}")
    if is_app and revision != code_heads():
        problems.append(f"Alembic revision {revision} is not this code's head ({code_heads()}): "
                        "check out the release that made the backup, or migrate after restoring")
    if problems:
        raise core.BackupError(f"restored {name} differs from the backup: " + "; ".join(problems[:5]))
    log.add(f"database {name} -> {target}: {part['tables']} tables, row counts equal, "
            f"revision {revision or 'n/a'}, {time.monotonic() - started:.1f}s")
    if is_app and run_smoke:
        log.add(f"API smoke on {target}: ok {smoke(pg.url(target))}")


def check_targets(manifest: dict, env: dict[str, str], pg: Pg) -> list[str]:
    """What the backup restores must be what THIS environment backs up: the manifest is
    not trusted to choose databases or a bucket. Returns the targets, for the prompt."""
    expected = databases(env, pg)
    found = sorted(manifest.get("databases") or {})
    if found != sorted(expected) or manifest.get("app_database") != pg.app_db:
        raise core.BackupError(f"the backup holds the databases {', '.join(found) or 'none'} "
                               f"(app: {manifest.get('app_database')}); this environment "
                               f"backs up {', '.join(expected)} (app: {pg.app_db}).")
    targets = [f"database {name}" for name in expected]
    if manifest.get("s3"):
        bucket = env.get("S3_BUCKET", "documents")
        if manifest["s3"].get("bucket") != bucket:
            raise core.BackupError(f"the backup holds the bucket {manifest['s3'].get('bucket')}; "
                                   f"this environment's bucket is {bucket}.")
        targets.append(f"bucket {bucket}")
    return targets


def confirm_live(folder: Path, env: dict[str, str], ask: Callable[[str], str] | None,
                 targets: list[str], known: bool) -> None:
    """The guards of --target live: never in production, never without a person typing."""
    if env.get("APP_ENV", "development").strip().lower() == "production":
        raise core.BackupError("--target live is refused when APP_ENV=production: a production "
                               "restore follows docs/RECOVERY.md with the owner present.")
    if ask is None and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise core.BackupError("--target live needs a person at a terminal to confirm.")
    phrase = f"restore {folder.name} over live"
    warning = "" if known else (
        "WARNING: this machine has no record of this backup (ledger.txt). Its content runs "
        "as the database owner: go on only if you trust where the folder was kept.\n"
        f"manifest SHA-256: {core.sha256(folder / core.MANIFEST)}\n")
    answer = (ask or input)(f"This REPLACES, from {folder.name}: {', '.join(targets)}.\n"
                            f"{warning}Type exactly: {phrase}\n> ")
    if answer.strip() != phrase:
        raise core.BackupError("not confirmed: nothing was changed.")


def restore_live(pg: Pg, manifest: dict, files: dict[str, Path], env: dict[str, str],
                 log: core.Log) -> None:
    for name in databases(env, pg):
        pg.restore(name, files[manifest["databases"][name]["file"]], live=True)
        log.add(f"LIVE database {name} replaced from the backup")
    if manifest.get("s3"):
        client, bucket = s3_client(env), env.get("S3_BUCKET", "documents")
        with tarfile.open(files[manifest["s3"]["file"]], "r") as tar:
            for member in tar:
                client.put_object(Bucket=bucket, Key=member.name, Body=tar.extractfile(member).read())
        log.add(f"LIVE bucket {bucket}: {manifest['s3']['objects']} objects uploaded")


def work_folder() -> Path:
    """A private folder for the decrypted files, on this machine's temp disk: never on the
    backup's own disk (which may be the external one) and never in the repository. Folders
    left by a run that was killed are removed first."""
    base = Path(tempfile.gettempdir())
    for stale in base.glob(f"{WORK}*"):
        if stale.is_dir() and time.time() - stale.stat().st_mtime > 3600:
            shutil.rmtree(stale, ignore_errors=True)
    return Path(tempfile.mkdtemp(prefix=WORK))


def clean_up(pg: Pg, work: Path, made: list[str], keep: bool) -> None:
    if not keep:
        for name in made:
            pg.drop_throwaway(name)
        if made:
            pg.drop_check_role()
    shutil.rmtree(work, ignore_errors=True)
    if work.exists():
        raise core.BackupError(f"the work folder {work} could not be deleted: it holds "
                               "decrypted data, delete it by hand.")


def open_backup(env: dict[str, str], source: str, log: core.Log, target: str) -> tuple[Path, dict, bool]:
    """Find the backup and check it against its manifest and this machine's ledger."""
    root = core.backup_root(env, REPO)
    folder = Path(source).resolve() if source else core.latest(root)
    if REPO.resolve() in folder.parents or not (folder / core.MARKER).is_file():
        raise core.BackupError(f"{folder} is not a backup folder made by scripts/backup.ps1 "
                               "outside the repository.")
    problems = core.verify(folder)
    if problems:
        raise core.BackupError("the backup does not match its manifest: " + "; ".join(problems[:5]))
    known = core.ledger_known(root, folder)
    manifest = core.read_manifest(folder)
    log.add(f"restore {target} of {folder.name}: manifest verified, {len(manifest['files'])} "
            f"files; {'known to' if known else 'NOT in'} this machine's ledger")
    return folder, manifest, known


def run(env: dict[str, str], *, source: str = "", target: str = "check", pg_mode: str = "",
        keep: bool = False, run_smoke: bool = True, echo: bool = True,
        allow_unencrypted: bool = False, ask: Callable[[str], str] | None = None) -> Path:
    """Check (and with target='live', apply) a backup; returns its folder."""
    log = core.Log(secrets=tuple(env.get(key, "") for key in core.SECRET_KEYS), echo=echo)
    folder, manifest, known = open_backup(env, source, log, target)
    pg = Pg(env, REPO, pg_mode)
    targets = check_targets(manifest, env, pg)
    cipher = backup_crypto.for_manifest(manifest, env, REPO, allow_unencrypted=allow_unencrypted)
    if target == "live":
        confirm_live(folder, env, ask, targets, known)
    work, made = work_folder(), []
    try:
        files = {entry["name"]: cipher.decrypt(folder / entry["name"], work)
                 for entry in manifest["files"]}
        for name, part in manifest["databases"].items():
            made.append(f"{name}{THROWAWAY_SUFFIX}")
            check_database(pg, name, part, files[part["file"]], log,
                           is_app=name == pg.app_db, run_smoke=run_smoke)
        if manifest.get("s3"):
            found = archive_problems(files[manifest["s3"]["file"]], manifest["s3"])
            if found:
                raise core.BackupError("; ".join(found))
            log.add(f"object archive: {manifest['s3']['objects']} objects, "
                    f"{manifest['s3']['bytes']} bytes, as recorded")
        if target == "live":
            restore_live(pg, manifest, files, env, log)
        log.add(f"RESTORE {'DONE' if target == 'live' else 'CHECK PASSED'}: {folder.name} "
                f"(made {manifest['created_utc']})")
    except core.BackupError as error:
        raise core.BackupError(log.clean(str(error))) from error
    finally:
        clean_up(pg, work, made, keep)
    return folder


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Balady Watch restore (docs/RECOVERY.md)")
    parser.add_argument("--from", dest="source", default="", help="backup folder (default: newest)")
    parser.add_argument("--target", choices=("check", "live"), default="check")
    parser.add_argument("--pg-mode", choices=("docker", "client"), default="")
    parser.add_argument("--keep", action="store_true", help="keep the *_restore_check databases")
    parser.add_argument("--skip-smoke", action="store_true")
    parser.add_argument("--allow-unencrypted", action="store_true",
                        help="tests only: read a backup that was written without encryption")
    args = parser.parse_args(argv)
    try:
        run(core.read_env(REPO / ".env"), source=args.source, target=args.target,
            pg_mode=args.pg_mode, keep=args.keep, run_smoke=not args.skip_smoke,
            allow_unencrypted=args.allow_unencrypted)
    except core.BackupError as error:
        print(f"\nRESTORE FAILED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
