# Review: feat/web-license-intake

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...da76cad8359f on 2026-12-14 14:03._

### Verdict
changes requested

### Findings
1. **[major]** web/src/app/cases/[id]/case-detail.tsx:11 — rule 2.5: `case-detail.tsx` is an existing oversized file that must not grow, but this diff grew it by 2 lines (import and `<CaseAssetStatus />`) without shrinking any part of it. Fix: extract an existing component or helper from `case-detail.tsx` into a separate file so `case-detail.tsx` shrinks overall.
2. **[major]** web/src/app/assets/upload/use-license-upload.ts:54 — rule 2.5: `useLicenseUpload` is 79 lines long, exceeding the 60-line limit for a function or component. Fix: extract helper handlers (such as `restart`, `failedToOpen`, or `confirm` outcome dispatch) outside the hook function to bring it under 60 lines.

### Notes
- Document download handling is well-hardened: links are fetched on demand, never persisted in state, sanitized for protocol (`http(s)` only), and opened in a detached tab (`opener = null`).
- Thorough client-side testing with Vitest covering permission guards, row filtering, pagination, and API error mappings (409/410).
