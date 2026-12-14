# Review: fix/backend-intake-hardening

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...04790d2ba478 on 2026-12-14 12:21._

### Verdict
approve with nits

### Findings
1. **[nit]** tests/test_importer.py:53 — rule 8.5: `day = date.today()` uses the system clock rather than a pinned date. Fix: use `TODAY` from `conftest` or pin a fixed date (e.g. `date(2026, 12, 14)`).
2. **[nit]** app/services/import_cli.py:25 — rule 7.1: `from app.services.tenants import ensure_tenant` is placed after `__all__`. Fix: move the import up with the other module imports before `__all__`.

### Notes
- The defense-in-depth XML protection in `app/services/import_file.py` (combining `check_archive` with the `openpyxl.DEFUSEDXML` and `openpyxl.LXML` checks) provides robust coverage against entity expansion and parser switching.
- `intake_cleanup.cleanup` properly utilizes `with_for_update(skip_locked=True)` on drafts and checks `Document` references to avoid deleting actively referenced files or racing against ongoing confirmations.
- Alembic migration `0019_intake_cleanup_marks.py` uses `batch_alter_table` cleanly, keeping SQLite compatibility intact for test runs alongside PostgreSQL.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...fa128d7c64c9 on 2026-12-14 13:52._

### Verdict
approve

### Findings
None.

### Notes
- The addition of `defusedxml` with fail-closed gating against `openpyxl.LXML` and lack of `openpyxl.DEFUSEDXML` provides solid defense-in-depth against XML entity expansion vulnerabilities.
- Multi-tenancy and branch scope isolation for `supersedes_asset_id` on draft confirmation are properly validated via `supersede.current_versions`, correctly returning 404 on unowned or out-of-scope assets.
- Unconfirmed drafts cleanup safely uses `with_for_update(skip_locked=True)` and verifies key uniqueness against `Document` rows before deletion, avoiding race conditions with concurrent draft confirmations.
- API contract artifacts (`openapi.json` and `web/src/types/api.d.ts`) were correctly regenerated in lockstep.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...67c28a66d5b3 on 2026-12-14 14:08._

### Verdict
approve

### Findings
None.

### Notes
- The CLI intake cleanup cleanly isolates tenant boundaries and handles missing S3 objects/store errors by recording an audit outcome of `failed` without interrupting other tenants.
- Moving the CLI Excel import to the shared `apply_plan` logic ensures that manual uploads via the server maintain version archiving and lock-branch guarantees instead of modifying expiry dates in place.
- Generated web contracts (`web/src/types/api.d.ts` and `web/src/schemas/generated/zod.gen.ts`) are completely in sync with the `openapi.json` changes.
- The `defusedxml` enforcement (`openpyxl.DEFUSEDXML and not openpyxl.LXML`) provides defensive fail-closed XML parsing.
