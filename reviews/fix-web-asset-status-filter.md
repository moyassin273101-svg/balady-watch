# Review: fix/web-asset-status-filter

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...c0f4988f303d on 2026-12-20 08:40._

### Verdict
approve

### Findings
None.

### Notes
- Clean fix that removes the duplicate «قيد التجديد» option from the asset status filter dropdown while preserving badge rendering and styling for historical `renewing` records.
- Associated documentation in `docs/features/renewal-submit-first.md` and unit tests in `web/src/lib/asset-status.test.ts` accurately cover the changes.
