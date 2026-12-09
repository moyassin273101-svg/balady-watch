# Review: feat/web-security-headers

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...254e859600fc on 2026-12-09 11:18._

### Verdict
approve

### Findings
None.

### Notes
- Detailed documentation in `web/docs/SECURITY_HEADERS.md` clarifies why COEP is omitted (to prevent breaking the Keycloak silent renewal iframe) and how the Robot JS consent dialog interacts with the CSP.
- Consolidating `NEXT_PUBLIC_*` URLs into `endpoints.ts` while re-exporting `API_URL` from `api.ts` keeps existing callers intact.
- Comprehensive test coverage for CSP generation, development vs. production differences, and `next.config.ts` header rules.
