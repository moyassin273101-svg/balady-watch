# Review: feat/backend-dashboard

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - feat/backend-branches...1114b44b96d3 on 2026-12-15 13:40._

### Verdict
approve

### Findings
None.

### Notes
- The unified SQL expression in `app/services/bands.py` (`band_expr`) ensures exact parity between `/dashboard/licenses` band counts and the filtered `/assets?band=` list totals.
- The constant query count assertion in `tests/test_dashboard_api.py` (`test_the_query_count_does_not_grow_with_branches`) effectively prevents N+1 query regressions across growing branch inventories.
- The action list's single `UNION ALL` query structure cleanly models urgency ranking across disparate entity states (uncovered expiring licenses vs. actionable human tasks) in a single paged trip.
- Deferring the k6 load testing scenario for the new dashboard routes is properly recorded in `docs/REVIEW_BACKLOG.md` without leaving untracked technical debt.
- All API contracts (`openapi.json`, `web/src/types/api.d.ts`, `web/src/schemas/generated/zod.gen.ts`) are kept strictly synchronized within backend session ownership boundaries.
