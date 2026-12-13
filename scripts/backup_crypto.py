"""Encryption at rest for backup artifacts with age (docs/RECOVERY.md "Encryption";
owner decision 2026-12-13, docs/DECISIONS.md).

age works with a key pair. Making a backup needs only the PUBLIC key (a recipient,
`age1...`), so the machine and the scheduled task that run the daily backup hold no secret
and cannot read old backups. Restoring needs the PRIVATE key (an identity file), which the
owner keeps off this machine (USB disk, password manager) and names in BACKUP_AGE_IDENTITY
only for a restore.

    BACKUP_AGE_RECIPIENTS   public keys, comma separated, or the path of a recipients file;
                            default: ~/.balady-watch/backup-recipients.txt
    BACKUP_AGE_IDENTITY     path of the private key file, outside the repository (restore)

An artifact is in clear on disk only between the dump and its encryption; a backup with no
recipient is refused unless the caller passes allow_unencrypted (tests). The private key is
never read by this code, only named to age, and never printed or logged.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from backup_core import BackupError

SUFFIX = ".age"
RECIPIENT = re.compile(r"^age1[a-z0-9]{20,}$")
KEY_DIR = ".balady-watch"
RECIPIENTS_FILE = "backup-recipients.txt"
IDENTITY_FILE = "backup-identity.txt"
INSTALL = "install it: winget install --id FiloSottile.age -e (docs/RECOVERY.md)"


def find_tool(name: str = "age") -> str:
    """The age binary: PATH, then winget's portable folder (PATH changes only reach new
    terminals and scheduled tasks created later)."""
    found = shutil.which(name)
    if found:
        return found
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    for exe in sorted(packages.glob(f"FiloSottile.age_*/age/{name}.exe")):
        return str(exe)
    raise BackupError(f"{name} is not installed; {INSTALL}.")


def _age(args: list[str], what: str) -> str:
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=3600,  # noqa: S603
                              check=False)
    except subprocess.TimeoutExpired as error:
        raise BackupError(f"age did not finish ({what}).") from error
    if done.returncode != 0:
        detail = " | ".join(done.stderr.strip().splitlines()[-2:])[:300]
        raise BackupError(f"age failed ({what}): {detail}")
    return done.stdout


class Plain:
    """No encryption: tests only (throwaway data)."""
    name = "none"

    def encrypt(self, path: Path) -> Path:
        return path

    def decrypt(self, path: Path, workdir: Path) -> Path:
        return path

    def describe(self) -> dict:
        return {"tool": "none"}


class Age:
    name = "age"

    def __init__(self, recipients: list[str] | None = None, recipients_file: Path | None = None,
                 identity: Path | None = None) -> None:
        self.exe = find_tool()
        self.recipients, self.recipients_file, self.identity = (recipients or [], recipients_file,
                                                                identity)

    def encrypt(self, path: Path) -> Path:
        """`path` -> `path.age`; the clear file is deleted only after age succeeded."""
        target = path.with_name(path.name + SUFFIX)
        args = [self.exe, "--encrypt", "-o", str(target)]
        for recipient in self.recipients:
            args += ["-r", recipient]
        if self.recipients_file:
            args += ["-R", str(self.recipients_file)]
        try:
            _age([*args, str(path)], f"encrypting {path.name}")
        except BackupError:
            target.unlink(missing_ok=True)
            raise
        if not target.is_file() or target.stat().st_size == 0:
            raise BackupError(f"age wrote no output for {path.name}.")
        path.unlink()
        return target

    def decrypt(self, path: Path, workdir: Path) -> Path:
        """`x.age` -> `workdir/x` in clear (the caller deletes the work folder)."""
        if self.identity is None:
            raise BackupError("this backup is encrypted: set BACKUP_AGE_IDENTITY to the path "
                              "of the private key file (kept outside the repository).")
        target = workdir / path.name.removesuffix(SUFFIX)
        _age([self.exe, "--decrypt", "-i", str(self.identity), "-o", str(target), str(path)],
             f"decrypting {path.name}")
        return target

    def describe(self) -> dict:
        version = _age([self.exe, "--version"], "version").strip()
        return {"tool": "age", "version": version,
                "recipients": len(self.recipients) + (1 if self.recipients_file else 0)}


def _outside(path: Path, repo: Path, what: str) -> Path:
    path, repo = path.expanduser().resolve(), repo.resolve()
    if path == repo or repo in path.parents:
        raise BackupError(f"{what} is inside the repository: keep keys outside it.")
    if not path.is_file():
        raise BackupError(f"{what} does not exist or is not a file.")
    return path


def from_env(env: dict[str, str], repo: Path, *, allow_unencrypted: bool = False,
             home: Path | None = None) -> Plain | Age:
    """The cipher for a new backup. Recipients are public keys: they may sit in .env."""
    if allow_unencrypted:
        return Plain()
    raw = env.get("BACKUP_AGE_RECIPIENTS", "").strip()
    default = (home or Path.home()) / KEY_DIR / RECIPIENTS_FILE
    if not raw and not default.is_file():
        raise BackupError("no encryption key: a backup holds personal data and is never "
                          "written unencrypted. Create a key pair once: powershell -File "
                          "scripts/backup.ps1 -NewKey (docs/RECOVERY.md \"Encryption\").")
    keys = [part.strip() for part in raw.split(",") if part.strip()]
    if keys and all(RECIPIENT.match(key) for key in keys):
        return Age(recipients=keys)
    if len(keys) > 1 or any(key.startswith("AGE-SECRET-KEY") for key in keys):
        raise BackupError("BACKUP_AGE_RECIPIENTS must hold public keys (age1...) or one "
                          "file path; never a private key.")
    return Age(recipients_file=_outside(Path(keys[0]) if keys else default, repo,
                                        "the recipients file"))


def for_manifest(manifest: dict, env: dict[str, str], repo: Path, *,
                 allow_unencrypted: bool = False) -> Plain | Age:
    """The cipher that reads an existing backup. The manifest is not trusted to say "no
    encryption": a real backup is never plain, so that needs the caller's flag (tests)."""
    tool = (manifest.get("encryption") or {}).get("tool")
    if tool == "none":
        if not allow_unencrypted:
            raise BackupError("this backup says it is not encrypted: real backups always "
                              "are, so it is refused.")
        return Plain()
    if tool != "age":
        raise BackupError(f"this backup is encrypted with '{tool}', which this version "
                          "cannot read.")
    raw = env.get("BACKUP_AGE_IDENTITY", "").strip()
    return Age(identity=_outside(Path(raw), repo, "BACKUP_AGE_IDENTITY") if raw else None)


def identity_warnings(env: dict[str, str], home: Path | None = None) -> list[str]:
    """Warnings (never a failure) when the private key is reachable from the machine that
    makes the backups: whoever takes this machine then has the backups and their key. The
    file is only looked for, never opened."""
    places = [(home or Path.home()) / KEY_DIR / IDENTITY_FILE]
    raw = env.get("BACKUP_AGE_IDENTITY", "").strip()
    if raw:
        places.append(Path(raw).expanduser())
    found = [str(place) for place in dict.fromkeys(places) if place.is_file()]
    return [f"WARNING: the backup private key is on this machine ({place}). Keep two offline "
            "copies (password manager and a USB stick) and remove it from here before "
            "production: with this machine's disk, anyone can open the backups "
            '(docs/RECOVERY.md "The private key").' for place in found]


def new_key(home: Path | None = None) -> tuple[Path, Path, str]:
    """Create a key pair once: the private key file and the recipients file under
    ~/.balady-watch. Returns (identity file, recipients file, public key). Refuses to
    replace an existing key: old backups would become unreadable."""
    folder = (home or Path.home()) / KEY_DIR
    identity, recipients = folder / IDENTITY_FILE, folder / RECIPIENTS_FILE
    if identity.exists() or recipients.exists():
        raise BackupError(f"a backup key already exists in {folder}: it is not replaced "
                          "(backups made with it would become unreadable).")
    folder.mkdir(parents=True, exist_ok=True)
    keygen = find_tool("age-keygen")
    _age([keygen, "-o", str(identity)], "creating the key pair")
    public = _age([keygen, "-y", str(identity)], "reading the public key").strip()
    if not RECIPIENT.match(public):
        raise BackupError("age-keygen did not return a public key.")
    recipients.write_text(public + "\n", encoding="utf-8")
    return identity, recipients, public
