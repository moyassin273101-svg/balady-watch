# Review: feat/backend-p2-docs

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...5eb8826cfba9 on 2026-12-07 02:22._

### Verdict
approve with nits

### Findings
1. **[nit]** docs/API_CONTRACT_P2.md:212 — rule 3.4: The table "Permissions added to `app/authz.py`" omits `assets:read`, even though it is specified as required for `GET /assets` (line 84) and `GET /dashboard/summary` (line 97). Fix: Add `assets:read` (all roles, scoped) to the permissions table.

### Notes
- The step-by-step REFramework adaptation in `docs/rpa/BALADY_ROBOT_CONTRACT.md` gives the owner clear guidance for Studio without leaking secrets or portal credentials.
- Returning `404` instead of `403` for out-of-scope branch items in P2 endpoints adheres to the least-privilege principle and prevents ID enumeration.
- Enforcing agent safety (no payment, accept-terms, or delete tools via automated tests) is well aligned with DESIGN §10.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...57d7b748f5c0 on 2026-12-07 02:25._

### Verdict
approve

### Findings
None.

### Notes
- The documentation establishes a clear, well-structured contract for P2 (Agent Core + RPA Bridge), separating the roadmap into modular PRs (P2.1 through P2.6) with exact schemas, status enums, and callback contracts.
- `AGENTS.md` ownership was properly updated to include `agents/` and `orchestrator/` before their introduction in P2.2/P2.3.
- Remember to regenerate `openapi.json` via `python cli.py export-openapi` in P2.1 as soon as the first new endpoints are implemented.
