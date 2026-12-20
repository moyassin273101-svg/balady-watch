# Review: feat/backend-masar-batch

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...3625345727d3 on 2026-12-20 22:37._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/masar_results.py:196 — rule 1.1: When `taken is not None`, the request number is already assigned to another case in the tenant. Calling `_conflict(..., str(taken.request_no), number)` sets `old == new == number`, producing an alert message that redundantly claims the robot reported `{number}` for a case already having `{number}` ("أبلغ روبوت مسار عن رقم طلب مختلف..."), and returns a verdict detail stating another request number was recorded for *this* case ("سُجّل لهذه الحالة رقم طلب آخر"). Fix: Differentiate the duplicate request number scenario across cases with an appropriate alert message (e.g. indicating `number` is already recorded for case `taken.case_id`) and an accurate verdict detail (e.g. "رقم طلب مسار هذا مسجّل بالفعل لحالة أخرى").
2. **[nit]** app/services/masar_results.py:73 — rule 7.1: `claimed_task(session, client, work_id, claim_id, at)` receives `claim_id` and `at`, but neither parameter is used inside the function (lease validation is executed separately via `check_claim()`). Fix: Remove `claim_id` and `at` from `claimed_task()`'s parameters and callers.

### Notes
- Multi-tenancy isolation is well handled: queries are strictly scoped to `client.tenant_id`, and unknown or cross-tenant `work_id` values return identical `unknown` verdicts without leaking data.
- Per-item transaction boundaries in `each()` cleanly isolate failed items so that an invalid or malformed item does not drop the rest of the batch.
- File size limits (code files ≤ 300, tests ≤ 500, functions ≤ 60) and API contract sync rules (`openapi.json`, `api.d.ts`, `zod.gen.ts`) are fully respected.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...4ec5184de799 on 2026-12-20 22:41._

### Verdict
approve with nits

### Findings
1. **[nit]** app/services/masar_results.py:192 — rule 1.1: in `_opened()`, `check_claim(task, body["claim_id"], at)` is evaluated after the `taken` check. If a result item arrives with an expired or mismatched lease and reports a request number already taken by another case, it logs an audit conflict and creates an `Alert` before the lease check can reject the item. Fix: consider placing `check_claim(task, body["claim_id"], at)` before the `taken` query (keeping it after the `mine.request_no == number` check which handles repeated reports).

### Notes
- Clean transactional isolation: each item runs in its own sub-transaction in `each()`, ensuring individual failures or validation errors never roll back successful items in the batch.
- Multi-tenancy is properly enforced across all models, queries, and error paths, preventing cross-tenant enumeration or leaks.
- All code files stay comfortably within the 300-line limit (and test files under 500 lines), with all individual functions well under 60 lines.
- User-facing text across alerts, timeline entries, and API errors adheres strictly to Modern Standard Arabic (فصحى).
- OpenAPI spec, TypeScript declarations, and Zod schemas are cleanly generated and in sync with the new batch endpoints.

## Round 3

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...9852aca48cbe on 2026-12-20 23:20._

### Verdict
owner approval

### Reason
merge of main (#125): resolves the docs/features/README.md index conflict, keeps both rows; no code change

### Approved commits
- 9852aca Merge remote-tracking branch 'origin/main' into feat/backend-masar-batch

### Findings
None.
