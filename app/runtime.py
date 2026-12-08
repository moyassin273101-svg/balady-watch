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
