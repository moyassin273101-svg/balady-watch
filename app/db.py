"""Database engine, session factory and declarative base.

`DATABASE_URL` selects the database: Postgres (docker compose, the normal setup) or
SQLite (quick local runs). The schema is owned by Alembic (`alembic/`); `init_db()`
upgrades it to the latest migration.
"""
import os

from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import Engine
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

engine: Engine = create_engine(DB_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


def init_db(bind: Engine | None = None) -> None:
    """Bring the database schema up to date (Alembic `upgrade head`)."""
    from app.migrations import upgrade_to_head

    upgrade_to_head(bind or engine)
