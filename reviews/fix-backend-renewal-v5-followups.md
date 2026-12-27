# Review: fix/backend-renewal-v5-followups

**Reviewed by:** round 1: gemini (gemini/gemini-3.5-flash); round 2: gemini (gemini/gemini-3.5-flash); round 3: gemini (gemini/gemini-3.5-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.5-flash) - origin/main...79c61d30de18 on 2026-12-27 14:24._

### Verdict
approve

### Findings
None.

### Notes
* Clear and robust implementation of the renewal v5 follow-ups, covering stage 12 archiving on manual task completion, manually supplied license expiry validation, and the Nafath proof recheck endpoint.
* All route changes are audited (`task.proof_recheck`), tenant/branch scoped, and correctly reflected in the OpenAPI contract and generated frontend schemas.

## Round 2

_Reviewer: gemini (gemini/gemini-3.5-flash) - origin/main...a190d30aa246 on 2026-12-27 15:10._

### Verdict
approve

### Findings
None.

### Notes
- Row locking with `with_for_update(populate_existing=True)` on both `Case` and `Task` during hand-off closure and proof recheck properly prevents concurrent decision race conditions.
- Date validation for `new_expiry_date` correctly references Riyadh local date (`riyadh_today`) to handle late-night boundary conditions.
- Generated API contract files (`openapi.json`, `web/src/types/api.d.ts`, `web/src/schemas/generated/zod.gen.ts`) are accurately in sync with endpoint schemas.

## Round 3

_Reviewer: gemini (gemini/gemini-3.5-flash) - origin/main...e753c00a98bf on 2026-12-27 15:35._

### Verdict
approve

### Findings
None.

### Notes
- **Row Locking**: Row locking (`with_for_update()`) on `Case` and `Task` during hand-off resolution safely prevents concurrent decision races and handles cancelled/closed cases cleanly.
- **Proof Recheck Route**: `POST /api/v1/tasks/{task_id}/proof-recheck` correctly bypasses the automated 3-failed-run limit for human-initiated rechecks while verifying robot availability, branch scope, and tenant isolation.
- **API Contract Sync**: Generated contract outputs (`openapi.json`, `web/src/types/api.d.ts`, and `web/src/schemas/generated/zod.gen.ts`) are completely updated and in sync with backend routes.
