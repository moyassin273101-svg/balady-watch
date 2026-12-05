"""Export the API's OpenAPI schema to `openapi.json` (the backend/frontend contract)."""
import json
from pathlib import Path

from fastapi import FastAPI

# Resolved from this module so the command works from any working directory.
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "openapi.json"


def render_openapi(app: FastAPI | None = None) -> str:
    """Return the OpenAPI schema as stable JSON (sorted keys, trailing newline)."""
    if app is None:
        from api.main import app as default_app
        app = default_app
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def is_up_to_date(path: Path = DEFAULT_PATH, app: FastAPI | None = None) -> bool:
    """True if `path` exists and matches the current schema."""
    return path.is_file() and path.read_text(encoding="utf-8") == render_openapi(app)


def export_openapi(path: Path = DEFAULT_PATH, app: FastAPI | None = None) -> bool:
    """Write the schema to `path`. Returns True if the file changed."""
    content = render_openapi(app)
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8", newline="\n")
    return True
