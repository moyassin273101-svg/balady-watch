# Review: feat/backend-step-outcomes

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...b7a529526d80 on 2026-12-20 15:55._

### Verdict
approve with nits

### Findings
1. **[nit]** api/schemas.py:168 — rule 2.5: 5 lines were added across `CaseItem` and `TaskOut` without offsetting shrinkage. `api/schemas.py` is listed among historically oversized files in `docs/CODE_RULES.md`. Fix: Ensure `api/schemas.py` remains strictly $\le 300$ lines; if nearing or above the limit, move `TaskOut` into `api/schemas_tasks.py` so `api/schemas.py` only shrinks.
2. **[nit]** app/portals/base.py:102 — rule 1.1: `for t in self.templates:` in `PortalAdapter.validate()` accesses `self.templates`, whereas lines 94 and 108 reference `self.template` (singular). Fix: Ensure `self.templates` is defined across all adapter definitions (e.g., via a property returning `(self.template,)`) or iterate over `(self.template,)` if multi-template adapter registration is deferred to PR 3.

### Notes
- Migration `0023_step_outcomes.py` includes a defensive downgrade check verifying that all four outcome columns are empty before proceeding, preventing silent data loss.
- Engine branching logic in `app/services/outcomes.py` is clean: idempotent, forward-only, and halts safely (`Branch.STUCK` with a single critical alert) when an outcome is missing or unrecognized.
- API contract artifacts (`openapi.json`, `web/src/types/api.d.ts`, and `web/src/schemas/generated/zod.gen.ts`) are fully synchronized, strictly adhering to team ownership boundaries.
- User-facing error strings and agent summary messages adhere strictly to Modern Standard Arabic (فصحى).
