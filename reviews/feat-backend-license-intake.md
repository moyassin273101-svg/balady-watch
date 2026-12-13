# Review: feat/backend-license-intake

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...1e1df9b3d6eb on 2026-12-13 16:49._

### Verdict
changes requested

### Findings
1. **[major]** api/schemas.py:171 — rule 2.5: `api/schemas.py` is explicitly designated as an oversized file that must not grow (`docs/CODE_RULES.md` and `docs/REVIEW_CHECKLIST.md` §2.5). Adding fields to `AssetItem` (+3 lines) and `DashboardSummary` (+2 lines) increased its line count by 5 lines without shrinking it elsewhere. Fix: Move the changed models (or other existing models in `api/schemas.py`) into a separate file (e.g. `api/schemas_assets.py` or into `api/schemas_intake.py`) so `api/schemas.py` shrinks rather than grows.
2. **[minor]** app/extractor.py:330 — rule 2.5: `app/extractor.py` is also listed among the oversized files that must not grow. Adding the intermediate variable `content = path.read_bytes() if data is None else data` added 1 net line to the file. Fix: Inline the expression into `parse_json(_run(provider, path.read_bytes() if data is None else data, mime, build_prompt()))` or extract helper functions to ensure the file does not grow.

### Notes
- Redacting model replies in `app/extractor.py:272` so certificate data is not written to technical logs is a clean implementation of the public repository security rules.
- Multi-tenancy checks, branch scoping, and ownership validation on drafts and status changes are consistently applied across both service and route layers.
- Migration `0017_license_intake` handles check constraints and foreign keys cleanly on both SQLite and PostgreSQL, with safe orphan detection on downgrade.
- Rate limiting for `/api/v1/licenses/extract` correctly routes into the moving-window LLM tier (`RATE_LIMIT_LLM_USER` / `RATE_LIMIT_LLM_TENANT`).

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...00758ec9c0bb on 2026-12-13 17:00._

### Verdict
approve

### Findings
None.

### Notes
- **Oversized files guard:** `api/schemas.py` was appropriately trimmed by moving `AssetItem` and `DashboardSummary` into `api/schemas_assets.py`, honoring the file size constraint that oversized files must only shrink.
- **Security controls:** Content sniffing (`sniff(data)`), random server-generated S3 keys, and omission of raw extractor model output from logs align cleanly with rules 1, 6, 7, and 9 of the security non-negotiables.
- **Audit & Rate limiting:** The new mutating routes (`POST /licenses/extract`, `POST /licenses/drafts/{id}/confirm`, `POST /assets/{id}/status`) are correctly wired into `CHANGING_ROUTES`, audited, and categorized under the user/tenant LLM rate limits.
- **Concurrency & History:** Serializing version creation with `lock_branch` and maintaining historical rows via `superseded_at` / `superseded_by_id` rather than destructive updates preserves multi-version queryability and case safety.
