# Review: feat/web-deraah-brand-2

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...6f531cf991ad on 2026-12-20 22:34._

### Verdict
changes requested

### Findings
1. **[major]** web/src/app/cases/[id]/case-detail.tsx:10 — rule 2.5: `case-detail.tsx` is explicitly listed in `docs/CODE_RULES.md` and `docs/REVIEW_CHECKLIST.md` as an oversized file that must not grow, but adding `import { pillClass } from "@/components/ui/status-pill";` increased the file's total line count by 1 line net. Fix: Keep the file from growing (for example, collapse the multi-line `<span>` on lines 72–74 onto a single line or move the changed presentation logic to a separate component).
2. **[nit]** web/src/components/branches/branch-table.tsx:40 — rule 2.2: The attention count badge writes pill styling inline (`inline-flex whitespace-nowrap rounded-full bg-danger px-2.5 py-0.5 text-xs font-semibold text-white`) instead of reusing `pillClass("danger")`. Fix: Use `pillClass("danger")` to keep status badge styling centralized.

### Notes
- Status pill contrast and tone mappings across the rest of the application align with the Deraah brand specification and are verified by unit tests in `asset-status.test.ts`.
- Documentation in `docs/features/deraah-brand.md` and `docs/features/README.md` is cleanly updated with part 2 screenshots and verification details.
