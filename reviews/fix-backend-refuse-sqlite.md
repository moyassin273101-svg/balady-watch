# Review: fix/backend-refuse-sqlite

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...cecd0228a299 on 2026-12-10 10:59._

### Verdict
approve with nits

### Findings
1. **[nit]** tests/test_refuse_sqlite.py:72 — rule 8.1: the CLI-output assertion depends on Rich not wrapping the first sentence; `result.output.replace("\n", "")` does not restore the space Rich drops at a line break, so a narrower console width (e.g. `COLUMNS` set in the environment) makes the substring miss and the test fail without a real regression. Fix: compare whitespace-normalized text (`"".join(result.output.split())` vs `"".join(SQLITE_AR.split())`) or assert a short unbreakable token such as `"APP_ENV=test"` together with the exit code.

### Notes
- Behavior check: `refuse_sqlite` runs before `init_db()` in `api/main.py` and before `connect()` in `workflows/worker.run()`, and before `_init_db_or_exit()` in `cli.py`; the tests patch `init_db`/`connect` with failing stubs, so the "before any migration or Temporal connection" claim is actually verified. Postgres is allowed, and the API unit suite is unaffected because `api_client` yields `TestClient` without entering it (lifespan not run).
- `python cli.py export-openapi --check` (CI) calls `app.openapi()` directly and never runs the lifespan, so this change does not alter `openapi.json`; no regeneration is needed.
- The change removes the no-Docker SQLite path for the API and worker. `.env.example`, `CLAUDE.md` and `DEMO_SCRIPT.md` are updated, but `app/db.py`'s module docstring ("SQLite (quick local runs)") and `docs/DECISIONS.md` ("On SQLite (development) the worker runs one activity at a time") still describe the old behavior, and README's "quick run without Docker" line is now only true for the dashboard/CLI. Consider recording the new policy in `DECISIONS.md`.
- `workflows/worker.py:33` `activity_slots` still documents "SQLite (local development and demos only)"; after this change the worker only accepts SQLite under `APP_ENV=test`. Worth a one-line docstring fix.
- The "MCP verification" section is not part of the diff; per checklist 9.1 the PR needs it (Context7 for the FastAPI lifespan usage). k6 is N/A (no list/search/large-table query); Playwright is N/A unless the web flow is touched.
