# Review: fix/web-pilot-quick-fixes

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...279079e2295f on 2026-12-13 15:49._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/app/cases/case-board.tsx:44 — rule 1.1: `branches.result.data` is passed directly to `<CaseFilters />` without fallback or optional chaining. If the branches query is pending, fails with an error, or returns undefined data, calling `branches.map()` in `CaseFilters` will throw an uncaught runtime TypeError. Fix: Pass `branches={branches.result?.data ?? []}` and provide a default `branches: BranchOut[] = []` parameter fallback in `CaseFilters`.
2. **[minor]** docs/web/pilot-quick-fixes/:1 — rule 2.4: The frontend owner owns `web/` only and frontend sections in `docs/features/` (`AGENTS.md`). Adding screenshot artifacts and a README under `docs/web/` touches documentation directories owned by the backend session. Fix: Place MCP verification screenshots inside `web/` or attach them directly in the PR description, or request the backend owner to commit them into `docs/`.

### Notes
- The fix for Refine's silent 10-row paging truncation when `pagination.mode === "off"` (`pageParams`) cleanly resolves the pilot data-truncation issue.
- Centralizing page-to-permission mapping in `lib/page-permissions.ts` and linking it directly to both the app shell route guard and sidebar items (`visibleNavItems`) improves consistency across roles.
- Modern Standard Arabic copy in `web/src/i18n/ar.json` and components adheres to Saudi business localization requirements.
