# Review: fix/backend-api-datetimes

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
