"""Postgres commands for backup and restore (docs/RECOVERY.md), in two modes:

    docker  (default) pg_dump / pg_restore / psql run INSIDE the compose `postgres` container
            over its local socket: no client install on Windows, no password on any command
            line, and the dump always comes from the server's own version of pg_dump.
    client  the same tools from PATH against DATABASE_URL (CI, or a server outside compose);
            the password travels in PGPASSWORD, never in the arguments.

Nothing here stops, restarts or resets a container, and the only databases ever dropped are
throwaway ones whose name ends in `_restore_check`.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
from pathlib import Path
from typing import IO
from urllib.parse import quote, unquote, urlsplit

from backup_core import BackupError

DB_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
THROWAWAY_SUFFIX = "_restore_check"
CHECK_ROLE = "bw_restore_check"   # owns the throwaway databases; no rights anywhere else


def check_name(name: str) -> str:
    if not DB_NAME.match(name):
        raise BackupError(f"'{name}' is not a database name this tool accepts "
                          "(lower-case letters, digits and _).")
    return name


class Pg:
    def __init__(self, env: dict[str, str], repo: Path, mode: str = "") -> None:
        self.mode = mode or env.get("BACKUP_PG_MODE", "") or "docker"
        self.user = env.get("POSTGRES_USER", "balady")
        self.app_db = check_name(env.get("POSTGRES_DB", "balady"))
        self.child_env = dict(os.environ)
        self.host, self.port, self.check_password = "127.0.0.1", 5432, ""
        if self.mode == "docker":
            self.prefix = ["docker", "compose", "-f", str(repo / "infra/docker-compose.yml"),
                           "--env-file", str(repo / ".env"), "exec", "-T", "postgres"]
            self.connect = ["-U", self.user]
        elif self.mode == "client":
            url = urlsplit(re.sub(r"^postgresql\+\w+://", "postgresql://",
                                  env.get("DATABASE_URL", "")))
            if url.scheme != "postgresql" or not url.hostname:
                raise BackupError("BACKUP_PG_MODE=client needs a Postgres DATABASE_URL.")
            self.user = unquote(url.username or self.user)
            self.app_db = check_name(url.path.lstrip("/") or self.app_db)
            self.prefix = []
            self.connect = ["-h", url.hostname, "-p", str(url.port or 5432), "-U", self.user]
            self.child_env["PGPASSWORD"] = unquote(url.password or "")
            self.host, self.port = url.hostname, url.port or 5432
        else:
            raise BackupError("BACKUP_PG_MODE must be 'docker' or 'client'.")

    def _run(self, tool: str, args: list[str], stdin: IO[bytes] | None = None,
             stdout: IO[bytes] | None = None, *, connect: bool = True,
             sandbox: bool = False, data: bytes | None = None) -> str:
        """Run one Postgres tool; returns its text output (empty when stdout is a file).
        A missing tool or a non-zero exit is a BackupError carrying the tool's own message.
        sandbox: connect as the unprivileged check role instead of the server's user."""
        where, env = self.connect, self.child_env
        if sandbox:
            where = [*self.connect[:-1], CHECK_ROLE]
            env = {**self.child_env, "PGPASSWORD": self.check_password}
        command = [*self.prefix, tool, *([*where, "--no-password"] if connect else []), *args]
        feed = {"input": data} if data is not None else {"stdin": stdin or subprocess.DEVNULL}
        try:
            done = subprocess.run(command, **feed,  # noqa: S603
                                  stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env, check=False, timeout=3600)
        except FileNotFoundError as error:
            raise BackupError(f"{command[0]} is not installed or not on PATH.") from error
        except subprocess.TimeoutExpired as error:
            raise BackupError(f"{tool} did not finish within an hour.") from error
        if done.returncode != 0:
            detail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-3:]
            hint = (" Is the stack running? (scripts/infra.ps1 status)"
                    if self.mode == "docker" else "")
            raise BackupError(f"{tool} failed (exit {done.returncode}): "
                              f"{' | '.join(detail)[:400]}.{hint}")
        return "" if stdout else done.stdout.decode("utf-8", "replace")

    def query(self, db: str, sql: str, *, sandbox: bool = False) -> list[list[str]]:
        out = self._run("psql", ["-X", "-At", "-F", "\t", "-v", "ON_ERROR_STOP=1",
                                 "-d", check_name(db), "-c", sql], sandbox=sandbox)
        return [line.split("\t") for line in out.splitlines() if line]

    def version(self) -> str:
        return self._run("pg_dump", ["--version"], connect=False).strip()

    def exists(self, db: str) -> bool:
        check_name(db)
        return bool(self.query(self.app_db, f"select 1 from pg_database where datname = '{db}'"))

    def size(self, db: str) -> int:
        return int(self.query(self.app_db, f"select pg_database_size('{check_name(db)}')")[0][0])

    def counts(self, db: str, *, sandbox: bool = False) -> dict[str, int]:
        """Exact row count of every table in the public schema."""
        selects = self.query(db, "select format('select %L, count(*) from public.%I', "
                                 "tablename, tablename) from pg_tables "
                                 "where schemaname = 'public' order by tablename",
                             sandbox=sandbox)
        if not selects:
            return {}
        rows = self.query(db, " union all ".join(row[0] for row in selects), sandbox=sandbox)
        return {name: int(count) for name, count in rows}

    def revision(self, db: str, *, sandbox: bool = False) -> str | None:
        """The Alembic revision stored in the database (None: it has no alembic_version)."""
        if not self.query(db, "select 1 from pg_tables where schemaname = 'public' "
                              "and tablename = 'alembic_version'", sandbox=sandbox):
            return None
        rows = self.query(db, "select version_num from public.alembic_version order by 1",
                          sandbox=sandbox)
        return ",".join(row[0] for row in rows) or None

    def check_versions(self) -> None:
        """A dump made by a pg_dump of another major version may not restore on this server
        (17 writes settings 16 does not know). The container's own tools always match."""
        # "pg_dump (PostgreSQL) 16.16 (Ubuntu 16.16-1.pgdg26.04+1)": the first number
        client = re.search(r"\(PostgreSQL\)\s+(\d+)", self.version())
        server = int(self.query(self.app_db, "show server_version_num")[0][0]) // 10000
        if not client or int(client.group(1)) != server:
            raise BackupError(f"pg_dump on PATH is '{self.version()}' but the server is "
                              f"PostgreSQL {server}: use the same major version, or "
                              "BACKUP_PG_MODE=docker.")

    def dump(self, db: str, dest: Path) -> None:
        """pg_dump -Fc of one database into `dest` (a consistent snapshot, taken online)."""
        with dest.open("wb") as out:
            self._run("pg_dump", ["-Fc", "-d", check_name(db)], stdout=out)
        if dest.stat().st_size < 100:
            raise BackupError(f"the dump of {db} is empty.")

    def recreate_throwaway(self, db: str) -> None:
        """Drop and create a throwaway database owned by the check role. Refuses any name
        that is not *_restore_check.

        The role is NOSUPERUSER with a password made for this run: a dump is SQL, and a
        dump from a disk someone else could write to must not run with the server's own
        (superuser) user, which could reach the live databases."""
        if not check_name(db).endswith(THROWAWAY_SUFFIX) or db == self.app_db:
            raise BackupError(f"{db} is not a throwaway database (*{THROWAWAY_SUFFIX}).")
        self.query(self.app_db, f'drop database if exists "{db}" with (force)')
        if not self.check_password:
            self.check_password = secrets.token_urlsafe(24)
            sql = (f"do $$ begin if not exists (select from pg_roles where rolname = "
                   f"'{CHECK_ROLE}') then create role {CHECK_ROLE}; end if; end $$;\n"
                   f"alter role {CHECK_ROLE} login nosuperuser nocreatedb nocreaterole "
                   f"noreplication nobypassrls password '{self.check_password}';\n")
            self._run("psql", ["-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", self.app_db, "-f", "-"],
                      data=sql.encode())               # by stdin: not on a command line
        self.query(self.app_db, f'create database "{db}" owner {CHECK_ROLE}')
        self.query(self.app_db, f'revoke connect on database "{db}" from public')

    def drop_throwaway(self, db: str) -> None:
        if check_name(db).endswith(THROWAWAY_SUFFIX) and db != self.app_db:
            self.query(self.app_db, f'drop database if exists "{db}" with (force)')

    def drop_check_role(self) -> None:
        """Remove the check role once it owns nothing (kept while --keep databases exist)."""
        owned = self.query(self.app_db, "select 1 from pg_database d join pg_roles r on "
                                        f"r.oid = d.datdba where r.rolname = '{CHECK_ROLE}'")
        if not owned:
            self.query(self.app_db, f"drop role if exists {CHECK_ROLE}")

    def restore(self, db: str, dump: Path, *, live: bool = False) -> None:
        """pg_restore a dump into `db`. A throwaway database is empty and gets the objects
        without owners; a live one is replaced in a single transaction (all or nothing),
        with its owners kept."""
        args = ["--exit-on-error", "-d", check_name(db)]
        args += (["--clean", "--if-exists", "--single-transaction"] if live
                 else ["--no-owner", "--no-privileges"])
        if not live and not db.endswith(THROWAWAY_SUFFIX):
            raise BackupError(f"{db} is not a throwaway database (*{THROWAWAY_SUFFIX}).")
        with dump.open("rb") as source:
            self._run("pg_restore", args, stdin=source, sandbox=not live)

    def url(self, db: str) -> str:
        """A SQLAlchemy URL for a throwaway database as the check role, for the API smoke
        (passed to the child process in its environment only, never printed)."""
        if not check_name(db).endswith(THROWAWAY_SUFFIX) or not self.check_password:
            raise BackupError(f"{db} is not a throwaway database of this run.")
        return (f"postgresql+psycopg://{CHECK_ROLE}:{quote(self.check_password, safe='')}"
                f"@{self.host}:{self.port}/{db}")
