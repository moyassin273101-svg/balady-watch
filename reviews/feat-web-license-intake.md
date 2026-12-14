# Review: feat/web-license-intake

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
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

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...57f8393af35e on 2026-12-14 14:08._

### Verdict
approve

### Findings
None.

### Notes
- Clean adherence to repository rules: files and functions strictly observe the ≤ 300-line and ≤ 60-line constraints.
- Security-sensitive behaviors (preventing reverse tabnabbing via `tab.opener = null`, protocol validation on presigned URLs, avoiding in-memory caching of download links) are well implemented.
- Robust Next.js 15 compatibility with asynchronous `params` and `searchParams` properly handled.
- Arabic i18n text adheres strictly to Modern Standard Arabic (فصحى).
