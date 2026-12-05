"""Balady Watch core package. Loads settings from the repo-root .env (if any)."""
from pathlib import Path

from dotenv import load_dotenv

# Real environment variables win over .env values.
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
