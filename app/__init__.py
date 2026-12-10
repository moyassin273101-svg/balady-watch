"""Balady Watch core package. Loads settings from the repo-root .env (if any)."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Real environment variables win over .env values. BALADY_DOTENV=0 skips the file (the
# unit tests run on a clean environment, tests/conftest.py).
if os.getenv("BALADY_DOTENV", "1") != "0":
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
