"""Where the platform runs (APP_ENV). Development-only features (the demo seed and driver,
the scripted agent model) refuse production."""
import os

PRODUCTION_AR = "هذا الأمر غير متاح في بيئة الإنتاج (APP_ENV=production)"


class ProductionRefusedError(RuntimeError):
    """A development-only feature was called in production (Arabic message)."""


def is_production() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() == "production"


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
