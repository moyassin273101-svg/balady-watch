# Review: fix/web-login-stall-404-retry

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...3b62dbc6ed13 on 2026-12-11 18:36._

### Verdict
`approve`

### Findings
None.

### Notes
- Query retry policy in `query-retry.ts` properly isolates transient failures (status 0 network errors, 5xx) from deterministic 4xx errors, eliminating unnecessary retry delays on 403/404 cases.
- Extracting `watchSession` into `web/src/lib/auth-session.ts` cleanly isolates OIDC session event management and makes the lifecycle easily testable with mock timers and events.
- Keying the session effect dependency on `onAuthRoute` (`isAuthRoute(usePathname())`) in `AuthProvider` prevents teardown and re-subscription churn during internal client-side navigations while reliably triggering session load on return from `/auth/callback`.
- Arabic copy in `ar.json` and client error fallbacks uses Modern Standard Arabic (فصحى) and conforms to Saudi localization standards.
