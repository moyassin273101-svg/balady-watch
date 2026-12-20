# Review: feat/web-deraah-brand-2

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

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

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...9d920a11ed9a on 2026-12-20 22:43._

### Verdict
approve

### Findings
None.

### Notes
* `case-detail.tsx` shrank by 1 line (159 lines, was 160), respecting the restriction that oversized files must not grow (§2.5).
* All status badges across the remaining screens now uniformly use `pillClass` / `PILL` / `PILL_TONE` tokens with verified WCAG AA contrast.
* Card corner radiuses were normalized to `rounded-xl` (12px) per the Deraah brand specification.
* Feature documentation in `docs/features/deraah-brand.md` and screenshots in `docs/features/deraah-brand/` thoroughly document before/after states for all updated screens.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...e199ba41b698 on 2026-12-21 00:06._

### Verdict
approve

### Findings
None.

### Notes
- The transition of status pills across views to use `pillClass` / `PILL` / `PILL_TONE` ensures consistent contrast ratios (meeting WCAG AA) and unified styling.
- `case-detail.tsx` respects the oversized-file shrinking rule (reduced by 1 line).
- Part 2 documentation in `docs/features/deraah-brand.md` has been thoroughly updated with browser verification notes, contrast ratios, and before/after screenshots.
