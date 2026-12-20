# Review: feat/backend-robot-clients

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...598c3498c74e on 2026-12-20 21:26._

### Verdict
approve

### Findings
None.

### Notes
- Clean segregation between machine robot clients and Keycloak user sessions: the `bwr_` token prefix check in `api/deps.py` prevents machine tokens from hitting user routes, while `api/batch.py` ensures user sessions cannot access batch RPA routes.
- Security non-negotiables are upheld: tokens are generated via `secrets.token_urlsafe`, returned once with `Cache-Control: no-store`, stored strictly as SHA-256 hashes, and excluded from logs and audit payloads.
- Two-tier rate limiting on `/rpa/batch` (per client IP before authentication, per `client_id` once verified) defends against brute-force attempts without starving legitimate robots.
- Codex round owed after 2026-12-22 is properly tracked in `docs/REVIEW_GATE.md`.
