"""Backup logic with no I/O beyond the backup folder (docs/RECOVERY.md): where backups
live, the SHA-256 manifest, retention, settings and a log that never holds a secret.
Used by scripts/backup_run.py and scripts/restore_run.py; standard library only.

A backup is one folder `bw-<UTC timestamp>` under the backup root, which is never inside
the repository:
    .balady-watch-backup   marker: retention deletes only folders that carry it
    manifest.json          every artifact with its size and SHA-256, row counts, revision
    backup.log             what ran and how long; no secret, no row data
    db-<name>.dump[.age]   pg_dump custom format, one per database
    s3-<bucket>.tar[.age]  the objects of the documents bucket
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

MARKER = ".balady-watch-backup"
MANIFEST = "manifest.json"
LOG = "backup.log"
LEDGER = "ledger.txt"             # in the backup root: folder name + manifest SHA-256
FAILED = "FAILED"                 # left, with the log, by a backup that did not finish
FORMAT = 1
NAME = re.compile(r"^bw-(\d{8}T\d{6}Z)$")
STAMP = "%Y%m%dT%H%M%SZ"
DEFAULT_RETENTION_DAYS = 14
# The only .env keys the backup scripts read (process environment first).
ENV_KEYS = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "DATABASE_URL", "APP_ENV",
            "S3_ENDPOINT", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_REGION",
            "BACKUP_DIR", "BACKUP_RETENTION_DAYS", "BACKUP_DATABASES", "BACKUP_PG_MODE",
            "BACKUP_AGE_RECIPIENTS", "BACKUP_AGE_IDENTITY")
SECRET_KEYS = ("POSTGRES_PASSWORD", "DATABASE_URL", "S3_ACCESS_KEY", "S3_SECRET_KEY")


class BackupError(RuntimeError):
    """A failure the operator must see: the message is safe to print and to log."""


def read_env(dotenv: Path | None, environ: dict[str, str] | None = None) -> dict[str, str]:
    """ENV_KEYS from the process environment, then from `.env` (no other key is read)."""
    environ = dict(os.environ if environ is None else environ)
    values: dict[str, str] = {}
    if dotenv is not None and dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
            if match and match.group(1) in ENV_KEYS:
                values[match.group(1)] = match.group(2).strip("\"'")
    values.update({key: environ[key] for key in ENV_KEYS if environ.get(key)})
    return {key: value for key, value in values.items() if value}


def backup_root(env: dict[str, str], repo: Path, home: Path | None = None) -> Path:
    """The folder that holds the backups: BACKUP_DIR, else ~/BaladyWatchBackups. Never
    inside the repository (a backup must never reach git) and never a relative path."""
    raw = env.get("BACKUP_DIR", "")
    root = Path(raw) if raw else (home or Path.home()) / "BaladyWatchBackups"
    if not root.is_absolute():
        raise BackupError("BACKUP_DIR must be an absolute path outside the repository.")
    root, repo = root.resolve(), repo.resolve()
    if root == repo or repo in root.parents:
        raise BackupError("BACKUP_DIR is inside the repository: choose a folder outside it "
                          "(a backup holds personal data and must never be committed).")
    return root


def retention_days(env: dict[str, str]) -> int:
    raw = env.get("BACKUP_RETENTION_DAYS", "") or str(DEFAULT_RETENTION_DAYS)
    if not raw.isdigit() or not 1 <= int(raw) <= 3650:
        raise BackupError("BACKUP_RETENTION_DAYS must be a whole number of days, 1 to 3650.")
    return int(raw)


def stamp_of(folder: Path) -> datetime | None:
    """When a backup folder was made, from its name (None: not a backup folder name)."""
    match = NAME.match(folder.name)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), STAMP).replace(tzinfo=UTC)
    except ValueError:
        return None


def new_folder(root: Path, now: datetime) -> Path:
    """Create `bw-<UTC timestamp>` with its marker; an existing folder is never reused."""
    folder = root / f"bw-{now.astimezone(UTC).strftime(STAMP)}"
    root.mkdir(parents=True, exist_ok=True)
    try:
        folder.mkdir()
    except FileExistsError as error:
        raise BackupError(f"{folder.name} already exists: wait a second and run again.") from error
    (folder / MARKER).write_text(f"balady-watch backup, format {FORMAT}\n", encoding="utf-8")
    return folder


def backups(root: Path) -> list[Path]:
    """This script's backup folders under `root`, oldest first: the name pattern and the
    marker file, real directories only (never a link to somewhere else)."""
    if not root.is_dir():
        return []
    found = [p for p in root.iterdir() if stamp_of(p) and p.is_dir() and not p.is_symlink()
             and (p / MARKER).is_file()]
    return sorted(found, key=lambda p: p.name)


def is_complete(folder: Path) -> bool:
    return (folder / MANIFEST).is_file()


def expired(root: Path, now: datetime, days: int) -> list[Path]:
    """Backup folders older than `days`. The newest complete backup is always kept, however
    old, so retention can never delete the last good backup."""
    complete = [p for p in backups(root) if is_complete(p)]
    newest = complete[-1] if complete else None
    limit = now.astimezone(UTC) - timedelta(days=days)
    return [p for p in backups(root) if p != newest and (stamp_of(p) or now) < limit]


def prune(root: Path, now: datetime, days: int) -> list[str]:
    """Delete the expired folders; returns their names. Nothing else under `root` is touched."""
    removed = []
    for folder in expired(root, now, days):
        if folder.parent.resolve() != root.resolve():      # belt and braces
            continue
        shutil.rmtree(folder)
        removed.append(folder.name)
    return removed


def sweep(root: Path) -> int:
    """Delete the data files of backups that never finished (an interrupted run can leave a
    dump in clear). Returns how many files were removed; logs and notes stay."""
    removed = 0
    for folder in backups(root):
        if not is_complete(folder):
            for path in artifacts(folder):
                path.unlink()
                removed += 1
    return removed


def ledger_add(root: Path, folder: Path) -> None:
    """Record the manifest's SHA-256 in this machine's ledger (`root/ledger.txt`). A copy
    of the backup on another disk can later be compared with it: the manifest itself is
    not signed, so whoever can write that disk could rewrite it."""
    with (root / LEDGER).open("a", encoding="utf-8") as handle:
        handle.write(f"{folder.name} {sha256(folder / MANIFEST)}\n")


def ledger_known(root: Path, folder: Path) -> bool:
    """True: this machine made the backup and its manifest is unchanged. False: this
    machine has no record of it. Raises when the record exists and the manifest differs."""
    try:
        lines = (root / LEDGER).read_text(encoding="utf-8").split("\n")
    except OSError:
        return False
    recorded = [line.split()[1] for line in lines
                if len(line.split()) == 2 and line.split()[0] == folder.name]
    if not recorded:
        return False
    if sha256(folder / MANIFEST) not in recorded:
        raise BackupError(f"{folder.name}: manifest.json is not the one this machine wrote "
                          "(ledger.txt): the backup was changed after it was made.")
    return True


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def artifacts(folder: Path) -> list[Path]:
    """The data files of a backup folder (everything but the marker, manifest and log)."""
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.name not in (MARKER, MANIFEST, LOG, FAILED))


def write_manifest(folder: Path, details: dict) -> dict:
    """Write manifest.json: every artifact with its size and SHA-256, plus `details`
    (databases with row counts and revision, the bucket summary, encryption, tools)."""
    files = [{"name": p.name, "bytes": p.stat().st_size, "sha256": sha256(p)}
             for p in artifacts(folder)]
    manifest = {"format": FORMAT, "folder": folder.name, **details, "files": files}
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                   encoding="utf-8")
    return manifest


def read_manifest(folder: Path) -> dict:
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BackupError(f"{folder.name} has no readable manifest.json: not a complete "
                          "backup.") from error
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise BackupError(f"{folder.name}: unknown manifest format.")
    return manifest


def verify(folder: Path) -> list[str]:
    """Why the folder does not match its manifest (empty: every file is present, unchanged,
    and nothing was added)."""
    manifest = read_manifest(folder)
    problems = []
    listed = {entry["name"]: entry for entry in manifest.get("files", [])}
    if not listed:
        problems.append("the manifest lists no files")
    for name, entry in listed.items():
        path = folder / name
        if Path(name).name != name or not path.is_file():
            problems.append(f"{name}: missing")
        elif path.stat().st_size != entry.get("bytes"):
            problems.append(f"{name}: size differs from the manifest")
        elif sha256(path) != entry.get("sha256"):
            problems.append(f"{name}: SHA-256 differs from the manifest")
    problems += [f"{p.name}: not in the manifest" for p in artifacts(folder)
                 if p.name not in listed]
    return problems


def latest(root: Path) -> Path:
    complete = [p for p in backups(root) if is_complete(p)]
    if not complete:
        raise BackupError(f"no complete backup under {root}.")
    return complete[-1]


@dataclass
class Log:
    """Lines for backup.log and the console. Every secret value given is replaced before a
    line is kept, so a tool's error text cannot leak one."""
    secrets: tuple[str, ...] = ()
    lines: list[str] = field(default_factory=list)
    echo: bool = True

    def clean(self, text: str) -> str:
        for secret in sorted((s for s in self.secrets if s and len(s) >= 4), key=len,
                             reverse=True):
            text = text.replace(secret, "***")
        return re.sub(r"(://[^:/@\s]+):[^@\s]+@", r"\1:***@", text)

    def add(self, text: str, now: datetime | None = None) -> None:
        line = f"{(now or datetime.now(UTC)).strftime('%Y-%m-%dT%H:%M:%SZ')} {self.clean(text)}"
        self.lines.append(line)
        if self.echo:
            print(line, flush=True)

    def save(self, folder: Path) -> None:
        (folder / LOG).write_text("\n".join(self.lines) + "\n", encoding="utf-8")
