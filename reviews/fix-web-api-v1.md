# Review: fix/web-api-v1

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...054023eeff92 on 2026-12-11 21:54._

### Verdict
approve

### Findings
None.

### Notes
- The separation between `API_URL` (the backend origin for CSP `connect-src`) and `API_BASE` (origin + `/api/v1` prefix for client requests) keeps Content Security Policy configuration clean while directing all web client calls to the versioned API.
- The contract test in `web/src/lib/endpoints.test.ts` validates that every path defined in `openapi.json` is prefixed with `/api/v1`.
