# Review: fix/backend-refuse-sqlite

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...d4c1d269a7f5 on 2026-12-10 11:04._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `docs/DECISIONS.md:38` — rule 1.1: the new row says "the local and weekly schemathesis scans already set `APP_ENV=test`", but `.github/workflows/security-weekly.yml` builds its `.env` from `.env.example` (which sets `APP_ENV=development`) and points `DATABASE_URL` at Postgres, and there is no local schemathesis script in the repo. The weekly scan still passes because it runs on Postgres, not because of `APP_ENV=test`, so the stated reason is false and would mislead the next person running the scan on SQLite. Fix: say the weekly scan runs on Postgres (its `.env` is `.env.example`), or set `APP_ENV=test` explicitly in the weekly job.

2. **[nit]** `README.md:36` — rule 1.1: this line sits under "Dashboard (Streamlit)" and replaced the dashboard's SQLite quick-run note with an API/worker warning. The dashboard and the CLI still accept SQLite (as the DECISIONS entry states), so the section now drops how to run the dashboard without Docker. Fix: keep the API/worker warning but say the dashboard/CLI still accept a `sqlite://` URL for a quick look.

3. **[nit]** `.env.example:29` — rule 1.1: "SQLite is for tests only … CLI commands such as seed/status still accept one" omits the frozen dashboard, which the DECISIONS entry explicitly keeps on SQLite. Fix: add the dashboard to that sentence so the two documents agree.

4. **[nit]** `app/db.py:4` — repo style (`pyproject.toml` `line-length = 100`; E501 is review-only, not a gate): the new docstring line is ~155 characters while the rest of the docstring wraps near 80. `workflows/worker.py:33` is ~103 as well. Fix: wrap both onto two lines.

### Notes
- Round 1's nit (`tests/test_refuse_sqlite.py:72`) is fixed: the assertion now compares whitespace-normalized output, so Rich wrapping cannot break it.
- The tests do verify ordering: `init_db` and `connect` are replaced with failing stubs, so "refuse before migration/Temporal connection" is actually exercised; `refuse_sqlite` also runs before `_init_db_or_exit()` in `cli.py worker`.
- `openapi.json` does not change: `export-openapi` never runs the lifespan.
- Per checklist 9.1 the PR still needs its "MCP verification" section (Context7 for the FastAPI lifespan usage); it is not visible in the diff.
- Minor test-hygiene: if `tests/test_refuse_sqlite.py::test_worker_command_prints_arabic_and_exits` is run alone, importing `workflows.worker` while `app.db.engine` is monkeypatched leaves the module-level `worker.db_engine` alias pointing at the fake after monkeypatch restores `app.db.engine`. Harmless today (no other test uses it), but patching `workflows.worker.db_engine` as well would remove the trap.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...f15238bba721 on 2026-12-10 11:09._

### Verdict
approve with nits

### Findings
1. **[nit]** app/runtime.py:1-2 — rule 1.1 (docs match the code): the module docstring still says the module only holds development-only features that "refuse production", but it now also holds `SQLITE_AR`, `SqliteRefusedError` and `refuse_sqlite()`. Fix: extend the docstring one line so a reader of the module knows the API/worker refuse SQLite outside `APP_ENV=test`.

2. **[nit]** tests/test_refuse_sqlite.py:37-49 — rule 8.1: the test is named "before_touching_the_db" and stubs `init_db` (and the worker test stubs `connect`), but the DECISIONS entry claims refusal also happens before the HTTPS check, which is not exercised (`check_https` returns early anyway with `APP_ENV` unset, so the test cannot tell whether it ran first). Fix: also `monkeypatch.setattr(main, "check_https", lambda: pytest.fail(...))` to pin the documented order, or narrow the DECISIONS wording.

### Notes
- Round 2's findings are all addressed: the DECISIONS scan wording is now accurate (weekly scan runs on Postgres), README explains the dashboard/CLI still take SQLite, `.env.example` mentions the frozen dashboard, and both docstrings are wrapped.
- Code order verifies the claim: `refuse_sqlite` precedes `init_db()`/`check_https()` in `api/main.py`, precedes `connect()` in `workflows/worker.run()`, and precedes `_init_db_or_exit()` in `cli.py worker`; the failing stubs prove the migration/connection ordering.
- `openapi.json` does not change: `export-openapi` never runs the lifespan, so no regeneration is needed.
- Per checklist 9.1 the PR still needs its "MCP verification" section (Context7 for the FastAPI lifespan startup). k6 is N/A (no list/search/large-table query); Playwright is N/A (no web flow touched).
- `cli.py worker` and `workflows/worker.run()` both call `refuse_sqlite`; this is intentional (the CLI needs the clean Arabic message before `_init_db_or_exit()`), not duplicated business logic.
