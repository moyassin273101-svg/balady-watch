"""The API and the case worker run on Postgres only: SQLite is refused unless APP_ENV=test."""
import asyncio
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import cli
from app.runtime import SQLITE_AR, SqliteRefusedError, refuse_sqlite


def fake_engine(dialect: str) -> SimpleNamespace:
    return SimpleNamespace(dialect=SimpleNamespace(name=dialect))


@pytest.mark.parametrize("env", [None, "development", "local", "production", " "])
def test_sqlite_refused_outside_tests(monkeypatch: pytest.MonkeyPatch, env: str | None) -> None:
    if env is None:
        monkeypatch.delenv("APP_ENV", raising=False)
    else:
        monkeypatch.setenv("APP_ENV", env)
    with pytest.raises(SqliteRefusedError, match="APP_ENV=test"):
        refuse_sqlite("sqlite")


@pytest.mark.parametrize("env", ["test", "TEST", " test "])
def test_sqlite_allowed_in_tests(monkeypatch: pytest.MonkeyPatch, env: str) -> None:
    monkeypatch.setenv("APP_ENV", env)
    refuse_sqlite("sqlite")


def test_postgres_always_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    refuse_sqlite("postgresql")


def test_api_startup_refuses_sqlite_before_touching_the_db(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import api.main as main
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(main, "engine", fake_engine("sqlite"))
    monkeypatch.setattr(main, "init_db", lambda: pytest.fail("init_db must not run"))

    async def start() -> None:
        async with main.lifespan(main.app):
            pass

    with pytest.raises(SqliteRefusedError):
        asyncio.run(start())


def test_worker_run_refuses_sqlite_before_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    import workflows.worker as worker
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(worker, "db_engine", fake_engine("sqlite"))

    async def no_connect() -> None:
        pytest.fail("connect must not run")

    monkeypatch.setattr(worker, "connect", no_connect)
    with pytest.raises(SqliteRefusedError):
        asyncio.run(worker.run())


def test_worker_command_prints_arabic_and_exits(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.db
    import workflows.worker  # noqa: F401  imported first: its db_engine alias stays the real one
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(app.db, "engine", fake_engine("sqlite"))
    monkeypatch.setattr(cli, "_init_db_or_exit", lambda: pytest.fail("no migration on SQLite"))
    result = CliRunner().invoke(cli.cli, ["worker"])
    assert result.exit_code == 1
    squash = "".join(result.output.split())          # Rich may wrap the line anywhere
    assert "".join(SQLITE_AR.split()) in squash
