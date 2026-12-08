"""Where the platform runs (APP_ENV). Development-only features (the demo seed, the scripted
agent model) refuse production."""
import os


def is_production() -> bool:
    return os.getenv("APP_ENV", "development").strip().lower() == "production"
