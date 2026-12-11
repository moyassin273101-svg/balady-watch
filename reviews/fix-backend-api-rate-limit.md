# Review: fix/backend-api-rate-limit

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...83b9d4493785 on 2026-12-11 21:28._

### Verdict
approve

### Findings
None.

### Notes
- Rate limiting is cleanly partitioned: signed-in users count per `(tenant_id, user_id)` (reads, writes, admin writes, and LLM uploads separately), anonymous requests and failed sign-in attempts count per client address, and robot callbacks count per address as well as per `(run_id, sha256(token)[:16])`.
- Untrusted `X-Forwarded-For` spoofing is safely mitigated by only evaluating proxy hops when the direct peer is listed in `RATE_LIMIT_TRUSTED_PROXIES`.
- Documenting 429 with the `Retry-After` header across all OpenAPI operations and exposing `Retry-After` in `CORSMiddleware` provides clear contract alignment for `web/`.
- As recorded in `docs/DECISIONS.md`, running multiple API worker processes in production will require switching from `memory://` to a shared storage backend (e.g., Redis) or delegating IP/user throttling to the reverse proxy before go-live.
