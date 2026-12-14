# Review: feat/web-case-triggers

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...0b33800102f2 on 2026-12-14 17:00._

### Verdict
changes requested

### Findings
1. **[major]** web/src/app/cases/[id]/case-detail.tsx:11 — rule 2.5: `case-detail.tsx` is explicitly listed in `docs/CODE_RULES.md` and `docs/REVIEW_CHECKLIST.md` §2.5 as an oversized file that must not grow. This change adds 2 lines (`CaseTypeBadge` import and element) without reducing lines elsewhere, increasing the file's line count. Fix: Extract a component or helper (e.g., timeline state mapping or the header block) into a separate file so that `case-detail.tsx` shrinks or remains at or below its prior line count.
2. **[nit]** docs/features/README.md:23 — rule 2.4: `docs/features/README.md` is strictly outside the frontend session's ownership boundary (`web/` and `web/`'s sections of `docs/features/<feature>.md`). Fix: Leave index updates in `docs/features/README.md` to backend PRs or note the cross-boundary update in the PR description.

### Notes
- Clean UI implementation with clear Modern Standard Arabic copy, comprehensive confirmation dialog showing before/after diffs, and thorough unit tests in `case-triggers.test.ts`.
- Good handling of edge cases in `withTemplate` to restore the saved robot when switching back to the row's saved template.
- Authorization gating correctly verifies `case_triggers:manage` in both `nav.ts` and `case-triggers.tsx` while properly relying on backend 403 API enforcement.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...aa15cf7ace35 on 2026-12-14 17:06._

### Verdict
approve

### Findings
None.

### Notes
- Row state separation in `useTriggerRow` and the `ConfirmChangeDialog` modal ensure explicit user confirmation before any `PATCH` mutation is dispatched.
- Offloading the case header markup into `CaseTitle` inside `case-asset-status.tsx` prevented line count growth in the oversized `case-detail.tsx`.
- All newly introduced UI copy adheres strictly to Modern Standard Arabic (فصحى) and is centralized in `ar.json`.
- Permission gating on `/admin/case-triggers` via `can(..., "case_triggers", "manage")` in both routing (`page-permissions.ts`, `nav.ts`) and component level correctly aligns with Casbin policies.
