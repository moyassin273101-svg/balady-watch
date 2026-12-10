# Review: fix/backend-api-datetimes

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...c83f02a0038f on 2026-12-09 19:05._

### Verdict
approve

### Findings
None.

### Notes
- Centralizing Saudi business time in `app/timeutil.py` (fixed UTC+3 Asia/Riyadh offset) cleanly resolves timezone boundary mismatches where UTC midnight differed from Riyadh calendar days.
- Adding `UtcDateTime` via Pydantic's `AfterValidator` ensures all serialised API timestamps carry an RFC 3339 timezone offset (`Z`) as expected by OpenAPI validators.
- Defining `DbId` (1..2,147,483,647) on incoming identifiers systematically replaces database-level integer overflow 500 errors with standard 422 validation responses.
- Dynamically enriching error statuses and union response schemas (for both `ErrorOut` and `ValidationErrors`) provides a complete OpenAPI contract matching runtime behavior.
- The new `scripts/schemathesis_local.py` tool enables safe, offline local fuzzing against an isolated SQLite test database with zero risk of external API key exposure.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...c2c9564951ab on 2026-12-09 21:00._

### Verdict
approve

### Findings
None.

### Notes
- `app/timeutil.py` cleanly centralizes the naive-UTC column conventions and Asia/Riyadh calendar boundaries without requiring an external tzdata dependency.
- Parameterizing caller-provided identifiers with `DbId` (constrained to `1..2147483647`) cleanly resolves the schemathesis ST101 integer-out-of-range 500s at the FastAPI validation layer.
- `api/errors.py` automatically keeps OpenAPI error responses (`ErrorOut`, `ValidationErrors`) synchronized with router dependencies and route handlers.
- The `clean_env` and `memory_storage` fixtures in `tests/conftest.py` ensure unit tests remain hermetic and prevent local `.env` settings or AWS credentials from leaking into test runs.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...97a22be0fc0b on 2026-12-10 10:36._

### Verdict
approve

### Findings
None.

### Notes
* Standardizing date calculations around `Asia/Riyadh` in `app/timeutil.py` (`riyadh_today`, `riyadh_date`, `riyadh_day_bounds`) resolves the date boundary discrepancies between UTC and Saudi local time.
* Moving `check_provider` and probe helpers to `app/llm_probe.py` allows `app/extractor.py` to shrink, respecting file-size limits.
* Explicitly annotating ID parameters and query bounds with `DbId` prevents unhandled database integer overflow errors (ST101).
* Generating wire SSE schema definitions and documenting standard error responses in `api/errors.py` brings `openapi.json` into strict contract compliance (ST103, ST108).
* Introducing `LLM_PROVIDER=fake` guarded by `is_local()` enables offline API fuzzing and upload testing without leaking requests or requiring external API keys.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...a03681cc051c on 2026-12-10 10:46._

### Verdict
owner approval

### Reason
rebase on main after #54: DECISIONS.md conflict resolved by keeping both rows

### Approved commits
- 3e736c9 fix: demo-seed's clock reaches the case opening and the mock robot's day (test_demo_seed passed only on 2026-12-09)
- 6ae7570 ci: the local and weekly schemathesis scans run the offline extractor, so POST /licenses/upload is exercised; expected scan findings: none
- 06fb0ee feat: a missing LLM configuration is never a per-request 5xx: production refuses to start without a usable provider, and LLM_PROVIDER=fake extracts offline (development/local/test only)
- ab8d752 refactor: the test-llm connectivity probe moves to app/llm_probe.py (extractor.py shrinks under its size limit)
- 48584ce test: the demo-seeded API tests keep their documents in memory (memory_storage), not on S3
- 5b9f2d0 test: unit tests never read the machine's .env (BALADY_DOTENV=0) and drop every .env.example variable per test, so they pass or fail as in CI
- 6cf192e docs: the 502 of /licenses/upload is the expected ST101 of a scan without an LLM key (owner)
- d3e8509 test: agent step times carry Z, and the stream contract is checked as wire variants plus the typed envelopes
- 9a38c7e docs: error shapes and statuses, RFC 3339 times and the Riyadh day in the API contract; the local schemathesis scan
- 5bfda1b feat: security.ps1 -Only schemathesis runs the weekly API fuzzing locally on its own SQLite file and port, with no LLM keys (nothing leaves the machine), and counts failures per check
- 6e52af7 fix: the case stream's schema describes each SSE message as sent (id a string of digits, data a JSON string with contentSchema), so ST108 can check it
- dc896e4 fix: every error status is in openapi.json ÔÇö 401/403/503 on every Keycloak route, 400 on bodies, 404/409/410/413/415/429/502 where raised, 422 as either FastAPI's field list or the platform's message (schemathesis ST103)
- 34c7b70 test: days_left on /assets, /licenses, /dashboard/summary, /cases, /cases/{id} and /me/tasks counts from the Riyadh date at 21:30 and 20:59 UTC
- 2b53b70 fix: ids from the caller are 1..2147483647 (DbId on path, query, form, body and Last-Event-ID): 422 instead of a 500 from "integer out of range"
- fa63afa fix: every datetime in the API responses carries its offset (UtcDateTime, RFC 3339 Z), the live stream too
- 939edcf fix: "today" is the Riyadh date (app/timeutil.py): days left, SLA, case opening, alert day; test_demo_seed no longer fails after midnight in Riyadh

### Findings
None.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...b7ff7be7df60 on 2026-12-10 11:50._

### Verdict
owner approval

### Reason
rebase on main after #55/#56: import-line conflict in api/main.py; b7ff7be test-only fix (Postgres engine stub so refuse_sqlite does not pre-empt the LLM check); 898 tests pass

### Approved commits
- b7ff7be test: the production-start test uses a Postgres engine, so refuse_sqlite (#56) does not stop it before the LLM check
- ba73890 fix: demo-seed's clock reaches the case opening and the mock robot's day (test_demo_seed passed only on 2026-12-09)
- 3a35402 ci: the local and weekly schemathesis scans run the offline extractor, so POST /licenses/upload is exercised; expected scan findings: none
- c3fbe48 feat: a missing LLM configuration is never a per-request 5xx: production refuses to start without a usable provider, and LLM_PROVIDER=fake extracts offline (development/local/test only)
- f69d8cf refactor: the test-llm connectivity probe moves to app/llm_probe.py (extractor.py shrinks under its size limit)
- 7bf232f test: the demo-seeded API tests keep their documents in memory (memory_storage), not on S3
- 3b024a4 test: unit tests never read the machine's .env (BALADY_DOTENV=0) and drop every .env.example variable per test, so they pass or fail as in CI
- dfe4664 docs: the 502 of /licenses/upload is the expected ST101 of a scan without an LLM key (owner)
- 3f53026 test: agent step times carry Z, and the stream contract is checked as wire variants plus the typed envelopes
- 1d22359 docs: error shapes and statuses, RFC 3339 times and the Riyadh day in the API contract; the local schemathesis scan
- aa6879c feat: security.ps1 -Only schemathesis runs the weekly API fuzzing locally on its own SQLite file and port, with no LLM keys (nothing leaves the machine), and counts failures per check
- e6da01d fix: the case stream's schema describes each SSE message as sent (id a string of digits, data a JSON string with contentSchema), so ST108 can check it
- 704f937 fix: every error status is in openapi.json ÔÇö 401/403/503 on every Keycloak route, 400 on bodies, 404/409/410/413/415/429/502 where raised, 422 as either FastAPI's field list or the platform's message (schemathesis ST103)
- 8e92068 test: days_left on /assets, /licenses, /dashboard/summary, /cases, /cases/{id} and /me/tasks counts from the Riyadh date at 21:30 and 20:59 UTC
- 716f9bd fix: ids from the caller are 1..2147483647 (DbId on path, query, form, body and Last-Event-ID): 422 instead of a 500 from "integer out of range"
- b8a5ba4 fix: every datetime in the API responses carries its offset (UtcDateTime, RFC 3339 Z), the live stream too
- 8b37976 fix: "today" is the Riyadh date (app/timeutil.py): days left, SLA, case opening, alert day; test_demo_seed no longer fails after midnight in Riyadh

### Findings
None.
