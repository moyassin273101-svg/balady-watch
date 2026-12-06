"""Run Alembic migrations from code (CLI `init`, API startup, seed reset, tests)."""
from pathlib import Path

from alembic.config import Config
from sqlalchemy import MetaData, inspect
from sqlalchemy.engine import Connection, Engine

from alembic import command

ROOT = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "0001_baseline"
# Tables of the pre-Alembic MVP schema (created with create_all before P1).
_MVP_TABLES = frozenset({"companies", "branches", "licenses", "alerts", "renewal_jobs"})


class SchemaStateError(RuntimeError):
    """The database is in a state the migrations cannot upgrade safely (unknown tables,
    duplicate branch codes or grants, ...). The message is Arabic and says what to fix."""


def alembic_config(connection: Connection | None = None) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _adopt_unversioned(connection: Connection) -> None:
    """Stamp an MVP database created before Alembic so its data is migrated, not lost."""
    tables = set(inspect(connection).get_table_names())
    if not tables or "alembic_version" in tables:
        return
    # Only SQLite: the MVP's create_all gave Postgres default constraint names
    # (licenses_pkey, ...) that migrations 0003/0004 do not expect.
    if tables == _MVP_TABLES and connection.dialect.name == "sqlite":
        command.stamp(alembic_config(connection), BASELINE_REVISION)
        return
    raise SchemaStateError(
        "قاعدة البيانات فيها جداول من غير سجل migrations — امسحها أو استخدم seed --reset"
    )


def upgrade_to_head(engine: Engine) -> None:
    """Upgrade `engine`'s database to the latest revision. Commits."""
    with engine.begin() as connection:
        _adopt_unversioned(connection)
        command.upgrade(alembic_config(connection), "head")


def reset_schema(engine: Engine) -> None:
    """Drop every table (whatever created it) and rebuild the latest schema. Destroys data."""
    with engine.begin() as connection:
        existing = MetaData()
        existing.reflect(bind=connection)
        existing.drop_all(bind=connection)
    upgrade_to_head(engine)


def downgrade_to_base(engine: Engine) -> None:
    """Run every downgrade back to an empty schema (migration tests). Commits."""
    with engine.begin() as connection:
        command.downgrade(alembic_config(connection), "base")
