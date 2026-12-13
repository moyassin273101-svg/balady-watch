"""Make one backup (docs/RECOVERY.md). Called by scripts/backup.ps1 and `infra.ps1 backup`.

    python scripts/backup_run.py [--skip-s3] [--allow-unencrypted] [--pg-mode docker|client]
    python scripts/backup_run.py --new-key      create the age key pair, once

What it does, online (nothing is stopped): pg_dump -Fc of the app database and the Keycloak
database, a tar of the documents bucket (robot screenshots and case documents), encryption
of every artifact, a SHA-256 manifest with row counts and the Alembic revision, a check of
the finished folder against its manifest, then retention. Temporal and Langfuse are not
backed up: they are rebuilt (docs/RECOVERY.md "What is rebuilt").

Exit 0: a complete, verified backup. Exit 1: it failed; the message says why, the folder
keeps only its log, and no partial dump is left behind.
"""

from __future__ import annotations

import argparse
import sys
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup_core as core  # noqa: E402
import backup_crypto  # noqa: E402
from backup_pg import Pg  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
Cipher = backup_crypto.Plain | backup_crypto.Age


def databases(env: dict[str, str], pg: Pg) -> list[str]:
    """BACKUP_DATABASES (comma separated), default: the app database and `keycloak`."""
    raw = env.get("BACKUP_DATABASES", "") or f"{pg.app_db},keycloak"
    names = [name.strip() for name in raw.split(",") if name.strip()]
    if pg.app_db not in names:
        raise core.BackupError(f"BACKUP_DATABASES must include the app database ({pg.app_db}).")
    return names


def dump_database(pg: Pg, name: str, folder: Path, log: core.Log, cipher: Cipher) -> dict:
    """Dump one database; row counts are taken before and after, so a restore can be
    compared with them even when rows changed while the dump ran."""
    started = time.monotonic()
    if not pg.exists(name):
        raise core.BackupError(f"database {name} does not exist on this server.")
    before = pg.counts(name)
    dest = folder / f"db-{name}.dump"
    pg.dump(name, dest)
    size, dest = dest.stat().st_size, cipher.encrypt(dest)      # in clear for this moment only
    after = pg.counts(name)
    tables = sorted(set(before) | set(after))
    rows = {t: [min(before.get(t, 0), after.get(t, 0)), max(before.get(t, 0), after.get(t, 0))]
            for t in tables}
    log.add(f"database {name}: {len(tables)} tables, {sum(after.values())} rows, "
            f"dump {size} bytes, {time.monotonic() - started:.1f}s")
    return {"file": dest.name, "tables": len(tables), "rows": rows,
            "revision": pg.revision(name), "database_bytes": pg.size(name)}


def s3_client(env: dict[str, str]) -> Any:  # noqa: ANN401 - boto3 has no public client type
    missing = [key for key in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY") if not env.get(key)]
    if missing:
        raise core.BackupError(f"{', '.join(missing)} not set: the documents bucket cannot be "
                               "read (use --skip-s3 only when there is no object storage).")
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=env["S3_ENDPOINT"],
                        aws_access_key_id=env["S3_ACCESS_KEY"],
                        aws_secret_access_key=env["S3_SECRET_KEY"],
                        region_name=env.get("S3_REGION", "us-east-1"),
                        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                                      retries={"max_attempts": 3}))


def dump_bucket(client: Any, bucket: str, folder: Path, log: core.Log,  # noqa: ANN401
                cipher: Cipher) -> dict:
    """Every object of the bucket into one tar (object keys stay inside the archive: they
    can carry file names, which do not belong in the manifest or the log)."""
    started = time.monotonic()
    dest = folder / f"s3-{bucket}.tar"
    count = size = 0
    with tarfile.open(dest, "w") as tar:
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket):
            for item in page.get("Contents", []):
                body = client.get_object(Bucket=bucket, Key=item["Key"])
                info = tarfile.TarInfo(name=item["Key"])
                info.size = body["ContentLength"]
                info.mtime = int(item["LastModified"].timestamp())
                tar.addfile(info, body["Body"])
                count, size = count + 1, size + info.size
    dest = cipher.encrypt(dest)
    log.add(f"bucket {bucket}: {count} objects, {size} bytes, {time.monotonic() - started:.1f}s")
    return {"file": dest.name, "bucket": bucket, "objects": count, "bytes": size}


def clear_failed(folder: Path, log: core.Log, reason: str) -> None:
    """A failed backup keeps its log and a FAILED note; partial dumps are deleted."""
    for path in core.artifacts(folder):
        path.unlink(missing_ok=True)
    (folder / core.MANIFEST).unlink(missing_ok=True)
    log.add(f"FAILED: {reason}")
    (folder / core.FAILED).write_text(log.clean(reason) + "\n", encoding="utf-8")
    log.save(folder)


def run(env: dict[str, str], *, skip_s3: bool = False, allow_unencrypted: bool = False,
        pg_mode: str = "", now: datetime | None = None, echo: bool = True) -> Path:
    """Make a backup; returns its folder. Raises BackupError (nothing partial is kept)."""
    now = now or datetime.now(UTC)
    log = core.Log(secrets=tuple(env.get(key, "") for key in core.SECRET_KEYS), echo=echo)
    root, days = core.backup_root(env, REPO), core.retention_days(env)
    cipher = backup_crypto.from_env(env, REPO, allow_unencrypted=allow_unencrypted)
    pg = Pg(env, REPO, pg_mode)
    names = databases(env, pg)
    swept = core.sweep(root)
    folder = core.new_folder(root, now)
    started = time.monotonic()
    try:
        pg.check_versions()
        if swept:
            log.add(f"removed {swept} leftover file(s) of unfinished backups")
        log.add(f"backup {folder.name}: databases {', '.join(names)}; pg mode {pg.mode}; "
                f"encryption {cipher.name}", now)
        details: dict = {"created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "pg_dump": pg.version(), "app_database": pg.app_db,
                         "databases": {name: dump_database(pg, name, folder, log, cipher)
                                       for name in names}}
        if skip_s3:
            log.add("bucket: skipped (--skip-s3)")
            details["s3"] = None
        else:
            details["s3"] = dump_bucket(s3_client(env), env.get("S3_BUCKET", "documents"),
                                        folder, log, cipher)
        details["encryption"] = cipher.describe()
        manifest = core.write_manifest(folder, details)
        problems = core.verify(folder)
        if problems:
            raise core.BackupError("the finished backup does not match its manifest: "
                                   + "; ".join(problems[:3]))
        total = sum(entry["bytes"] for entry in manifest["files"])
        log.add(f"complete: {len(manifest['files'])} files, {total} bytes, "
                f"{time.monotonic() - started:.1f}s, in {folder}")
        core.ledger_add(root, folder)
    except BaseException as error:           # also Ctrl+C: no dump may stay behind in clear
        reason = str(error) if isinstance(error, core.BackupError) else (
            f"{type(error).__name__}: {error}")
        clear_failed(folder, log, reason)
        if not isinstance(error, Exception):
            raise
        raise core.BackupError(log.clean(reason)) from error
    for warning in backup_crypto.identity_warnings(env):
        log.add(warning)                     # a warning only: the backup is complete
    removed = core.prune(root, now, days)
    log.add(f"retention {days} days: removed {len(removed)} old backup(s)"
            + (f" ({', '.join(removed)})" if removed else ""))
    log.save(folder)
    return folder


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Balady Watch backup (docs/RECOVERY.md)")
    parser.add_argument("--skip-s3", action="store_true", help="no object storage here")
    parser.add_argument("--allow-unencrypted", action="store_true",
                        help="tests only: a backup holds personal data and must be encrypted")
    parser.add_argument("--pg-mode", choices=("docker", "client"), default="")
    parser.add_argument("--new-key", action="store_true", help="create the key pair, once")
    args = parser.parse_args(argv)
    try:
        if args.new_key:
            identity, recipients, public = backup_crypto.new_key()
            print(f"Public key (not secret): {public}\nRecipients file: {recipients}\n"
                  f"PRIVATE key file: {identity}\nMove the private key file off this machine "
                  "(USB disk and a second copy): without it no backup can be restored "
                  "(docs/RECOVERY.md \"Encryption\").")
            return 0
        run(core.read_env(REPO / ".env"), skip_s3=args.skip_s3,
            allow_unencrypted=args.allow_unencrypted, pg_mode=args.pg_mode)
    except core.BackupError as error:
        print(f"\nBACKUP FAILED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
