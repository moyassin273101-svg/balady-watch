# Review: fix/web-token-memory

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...ca54389f3661 on 2026-12-13 16:17._

### Verdict
changes requested

### Findings
1. **[major]** web/src/providers/auth-provider.tsx:24 — rule 2.5: the `AuthProvider` component is 86 lines long (lines 24–109), exceeding the 60-line maximum limit for functions and React components (`docs/CODE_RULES.md`, `docs/REVIEW_CHECKLIST.md` §2.5). Fix: extract internal auth lifecycle logic (such as `loadUser` or `login`/`logout` handlers) into a helper hook or separate module to bring `AuthProvider` to 60 lines or fewer.

### Notes
- The in-memory token storage pattern (`InMemoryWebStorage`) and silent sign-in via the Keycloak SSO session are cleanly designed and well tested.
- The feature handoff document (`docs/features/web-session.md`) is detailed, covering storage audit findings, edge cases, and local timing measurements.
- User-facing text in `web/src/app/auth/callback/page.tsx` strictly adheres to Modern Standard Arabic rules.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...f9c18486ba8e on 2026-12-13 16:21._

### Verdict
approve

### Findings
None.

### Notes
- Storing access/refresh tokens in `InMemoryWebStorage` while keeping sign-in PKCE state in `sessionStorage` cleanly removes tokens at rest without breaking reloads via silent authentication.
- Moving the provider state machine into `web/src/providers/use-auth-state.ts` maintains `AuthProvider` and `useAuthState` well under the 60-line function/component threshold.
- Legacy storage cleanup (`purgeStoredUsers`) ensures previous session tokens stored in `localStorage` or `sessionStorage` by older builds are evicted on initialization.
