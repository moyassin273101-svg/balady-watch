# Review: feat/backend-branches

**Reviewed by:** round 1: gemini (gemini/gemini-3.5-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.5-flash) - origin/main...85880b29f08b on 2026-12-15 11:52._

### Verdict
approve

### Findings
None.

### Notes
- **Branch scoping & safety:** Scoping rules (`branches:manage` for global, region, and branch grants) are thoroughly checked at both API and service layers, including multi-tenant isolation and region boundary validation.
- **Data integrity:** Deactivation safeguards appropriately prevent disabling branches with active cases, and open due cases/license intake routines correctly exclude inactive branches.
- **Master Sheet import:** The preview-to-commit transaction design and Hijri-to-Gregorian tolerance check provide robust sheet import behavior without risky network/clock dependencies.
- **Contract & documentation synchronization:** `openapi.json`, generated web types (`api.d.ts`, `zod.gen.ts`), audit mappings, and `docs/features/branches.md` are completely updated and aligned with the diff.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...f333ff701fa5 on 2026-12-15 12:27._

### Verdict
approve

### Findings
None.

### Notes
- Multi-tenancy and scoping are consistently applied across branch operations and master sheet import planning (including region-level permissions and tenant boundary checks).
- File size and function length constraints are well-respected across all new and touched modules (all code files <= 300 lines, test files <= 500 lines, functions <= 60 lines).
- Generated API contract files (`openapi.json`, `web/src/types/api.d.ts`, `web/src/schemas/generated/zod.gen.ts`) were correctly kept in sync within the same PR.
- Downgrade migration safely guards against data loss when inactive branches, attributes, or master imports exist in the database.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...e0e769796393 on 2026-12-15 13:21._

### Verdict
approve

### Findings
None.

### Notes
- The master sheet import cleanly mirrors the license import's preview → commit pattern, reusing `license_imports` storage, DefusedXML safety, bounded cell parsing, and preview cleanup.
- Approximate Hijri validation via the tabular Islamic calendar (`app/hijri.py`) with a ±1 day tolerance is cleanly isolated as a non-blocking warning, correctly ensuring stored dates always use the authoritative Gregorian value.
- Multi-tenancy and granular authorization scopes (tenant-wide, region grant, branch grant) are thoroughly enforced on both branch CRUD and row-by-row master sheet operations.
- All newly introduced and modified files comply with line count (≤ 300 lines code, ≤ 500 lines tests) and function length (≤ 60 lines) constraints.
- Generated web artifacts (`web/src/types/api.d.ts` and `web/src/schemas/generated/zod.gen.ts`) are kept in sync with the updated `openapi.json`.
