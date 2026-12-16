# Review: feat/web-branches-api

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...868b37c0fba7 on 2026-12-16 16:17._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/lib/branch-profile.ts:44 — rule 1.1: `branch.attributes?.[field]?.trim()` assumes attribute values in `attributes` are always strings. If the backend returns numeric values for master-sheet attributes (e.g. `cr_number`, `licensed_area`, or `contract_area` imported from Excel numeric cells), `?.trim()` does not short-circuit because numbers are non-nullish; calling `.trim()` on a number throws `TypeError: ...trim is not a function` and crashes the component render. Fix: safely check the type or coerce before trimming, e.g. `const raw = branch.attributes?.[field]; if (raw == null) return null; const value = String(raw).trim(); return value || null;`.
2. **[nit]** docs/REVIEW_BACKLOG.md:17 — rule 2.4: `docs/REVIEW_BACKLOG.md` sits under `docs/` (owned by backend in `AGENTS.md`), whereas frontend owns `web/` and `web/`'s sections of `docs/features/`. Even though this maintains the `## Web` backlog section, consider clarifying in `AGENTS.md` that the frontend session may edit its section in `docs/REVIEW_BACKLOG.md`.

### Notes
- Great refactor replacing the interim source and removing both `web/src/lib/branches-source.ts` and `web/src/lib/scope-reads.ts`.
- Switching `/branches/[code]` to `/branches/[id]` cleanly resolves URL encoding issues with branch codes containing special characters (e.g., `#`, `.`, `..`).
- The fallback in `regionsById()` to populate region names from `/branches` when `GET /regions` returns 403 ensures regional managers without `regions:read` still see region names for open branches.
