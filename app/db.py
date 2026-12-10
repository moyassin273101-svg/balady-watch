"""Database engine, session factory and declarative base.

`DATABASE_URL` selects the database: Postgres (docker compose, the normal setup) or
SQLite (tests, and quick CLI/dashboard looks; the API and the worker refuse it unless
APP_ENV=test). The schema is owned by Alembic (`alembic/`); `init_db()`
upgrades it to the latest migration.
"""
import os
from typing import Any

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import declarative_base, sessionmaker

DB_URL = os.getenv("DATABASE_URL", "sqlite:///balady_watch.db")

# Deterministic constraint names: migrations can refer to them on every backend.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Base = declarative_base(metadata=MetaData(naming_convention=NAMING_CONVENTION))



def fix_sqlite_transactions(eng: Engine) -> Engine:
    """Make SAVEPOINTs (session.begin_nested) safe on SQLite. Returns eng.

    pysqlite opens transactions on its own, lazily (not before SELECT or SAVEPOINT), so a
    savepoint taken after only SELECTs becomes the outermost transaction and RELEASE commits
    it for real. SQLAlchemy's documented fix: switch the driver's handling off and emit BEGIN
    ourselves. No-op for other backends.
    """
    if eng.dialect.name != "sqlite":
        return eng

    @event.listens_for(eng, "connect")
    def _no_driver_transactions(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.isolation_level = None

    @event.listens_for(eng, "begin")
    def _begin(conn: Connection) -> None:
        conn.exec_driver_sql("BEGIN")

    return eng


engine: Engine = fix_sqlite_transactions(create_engine(DB_URL, echo=False))
SessionLocal = sessionmaker(bind=engine)


def init_db(bind: Engine | None = None) -> None:
    """Bring the database schema up to date (Alembic `upgrade head`)."""
    from app.migrations import upgrade_to_head

    upgrade_to_head(bind or engine)
