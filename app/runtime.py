"""Where the platform runs (APP_ENV). Development-only features (the demo seed and driver,
the scripted agent model) refuse production."""
import os

PRODUCTION_AR = "هذا الأمر غير متاح في بيئة الإنتاج (APP_ENV=production)"


class ProductionRefusedError(RuntimeError):
    """A development-only feature was called in production (Arabic message)."""


# Where offline stand-ins (LLM_PROVIDER=fake) may run: a developer machine, CI, a scan.
LOCAL_ENVS = frozenset({"development", "local", "test"})


def app_env() -> str:
    return os.getenv("APP_ENV", "development").strip().lower()


def is_production() -> bool:
    return app_env() == "production"


def is_local() -> bool:
    """APP_ENV is development, local or test (not production, not anything else)."""
    return app_env() in LOCAL_ENVS


def refuse_production() -> None:
    """Every entry point of a development-only feature calls this first."""
    if is_production():
        raise ProductionRefusedError(PRODUCTION_AR)


SQLITE_AR = ("قاعدة بيانات SQLite مخصّصة للاختبارات فقط (APP_ENV=test). شغّل Postgres "
             "(powershell -File scripts/infra.ps1 up) واضبط DATABASE_URL في ملف .env")


class SqliteRefusedError(RuntimeError):
    """The API or the worker was started on SQLite outside tests (Arabic message)."""


def refuse_sqlite(dialect: str) -> None:
    """The API and the case worker run on Postgres only; SQLite is for APP_ENV=test.

    `dialect` is the engine's dialect name (engine.dialect.name)."""
    if dialect == "sqlite" and os.getenv("APP_ENV", "").strip().lower() != "test":
        raise SqliteRefusedError(SQLITE_AR)
