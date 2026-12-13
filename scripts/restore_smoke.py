"""API smoke against a restored database (called by scripts/restore_run.py with
DATABASE_URL pointing at the throwaway database; never run it against a live one).

Starts the real API in-process (its start-up checks and migrations run), asks for a
protected route without a token (401 expected, so nothing is read through the API), then
reads one row of each key table through the ORM, which fails if the restored schema does
not match the models. Prints one JSON line of row counts: no row data.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from api.main import app
    from app.db import SessionLocal, engine
    from app.models import Asset, AuditLog, Branch, Case, Document, Task, Tenant, User

    if not engine.url.database or not engine.url.database.endswith("_restore_check"):
        print("restore_smoke runs only against a *_restore_check database.", file=sys.stderr)
        return 2
    with TestClient(app) as client:
        status = client.get("/api/v1/cases").status_code
    if status != 401:
        print(f"GET /api/v1/cases without a token answered {status}, expected 401.",
              file=sys.stderr)
        return 1
    counts = {}
    with SessionLocal() as session:
        for model in (Tenant, Branch, Asset, Case, Task, Document, User, AuditLog):
            session.execute(select(model).limit(1)).all()          # the mapping fits
            counts[model.__tablename__] = session.scalar(select(func.count()).select_from(model))
    print(json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
