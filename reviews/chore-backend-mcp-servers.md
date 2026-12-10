# Review: chore/backend-mcp-servers

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...a336a6386903 on 2026-12-10 09:54._

### Verdict
approve with nits

### Findings
1. **[nit]** .mcp.json:43 — rule 1.1: Bash-style parameter expansion (`${POSTGRES_DB:-balady}` and `${CONTEXT7_API_KEY:-}`) may not be evaluated with fallback defaults by Claude Code's MCP environment variable resolver. If `POSTGRES_DB` is not defined in the user's process environment (`docs/MCP.md` only instructs setting `MCP_DB_PASSWORD`), the connection string risks using the unexpanded literal string `${POSTGRES_DB:-balady}` and failing to connect to PostgreSQL. Fix: set the database name to `balady` directly in the connection string (`postgresql://bw_mcp_readonly:${MCP_DB_PASSWORD}@127.0.0.1:5432/balady`), and change `${CONTEXT7_API_KEY:-}` to `${CONTEXT7_API_KEY}` on line 51.

### Notes
- The separation of privileges for `bw_mcp_readonly` (restricting DDL/DML, enforcing `default_transaction_read_only`, and applying default table privileges) is cleanly implemented and aligns with `docs/SECURITY.md`.
- `tests/load/smoke.js` cleanly enforces localhost/127.0.0.1 boundaries to guarantee load runs remain strictly local.
