# Review: feat/backend-asset-read-error-codes

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...d866f4b659bd on 2026-12-14 16:45._

### Verdict
approve

### Findings
None.

### Notes
* Clean extraction of `_item()` in `app/services/assets.py` to keep item formatting unified and DRY between `list_assets` and `get_asset`.
* Restricting `CodedError` strictly to statuses 409 and 410 correctly safeguards `403` auditing via `audit_denied` while giving frontend screens reliable machine-readable branching signals.
* Full API contract synchronization was performed (`openapi.json`, `web/src/types/api.d.ts`, `web/src/schemas/generated/zod.gen.ts`, and `docs/features/license-intake.md`).

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...5824984bcc5d on 2026-12-14 17:19._

### Verdict
approve

### Findings
None.

### Notes
* **Clean error abstraction:** Limiting `CodedError` to statuses 409 and 410 ensures HTTP 403 refusals remain plain `HTTPException`s that are properly audited via `audit_denied`.
* **Safe idempotency:** Re-confirming a confirmed draft or re-committing an import safely returns the saved result with `session.rollback()` on the row lock, preventing duplicate records or unwanted audit events.
* **Strict tenant & branch scoping:** `GET /assets/{asset_id}` correctly verifies branch permissions via `asset_in_scope` and masks cross-branch/cross-tenant resources with identical 404 responses.
* **Contract synchronization:** `openapi.json`, `web/src/types/api.d.ts`, and `web/src/schemas/generated/zod.gen.ts` are cleanly regenerated in sync with backend routes and schemas, touching no unauthorized `web/` files.
