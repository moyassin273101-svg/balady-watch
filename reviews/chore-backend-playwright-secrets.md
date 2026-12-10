# Review: chore/backend-playwright-secrets

**Reviewed by:** round 1: opencode (opencode/mimo-v2.6-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to opencode/mimo-v2.6-flash-free:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')

## Round 1

_Reviewer: opencode (opencode/mimo-v2.6-flash-free; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...c38a3fd49539 on 2026-12-10 14:03._

### Verdict
approve with nits

### Findings
1. **[minor]** `.mcp.json:16-17` (with `docs/MCP.md:73`) — rule 1.1 (edge cases): the Playwright MCP server now hard-fails when `.playwright-mcp/secrets.env` is missing (the PR's own docs say ENOENT), but nothing in the documented one-time setup (`scripts/setup-dev.ps1`, referenced by AGENTS.md "One-time setup per clone") creates that file. A fresh clone therefore ships with a dead `playwright` server, and the mandatory Playwright verification step fails until someone happens to read the snippet in `docs/MCP.md`. Fix: create the file (empty when `KC_DEMO_PASSWORD` is unset) in `scripts/setup-dev.ps1`, or add the step to the one-time setup line in `AGENTS.md`, so setup and config cannot drift apart.
2. **[nit]** `tests/test_mcp_config.py:20` — rule 1.2 (clear failure): `args.index("--secrets")` raises `ValueError` if the flag is ever removed, which reports as a test *error* rather than a clear assertion. Fix: `assert "--secrets" in args` first, then index.
3. **[nit]** `docs/MCP.md:69` — rule 1.1 (edge cases): if `.env` is absent or has no `KC_DEMO_PASSWORD=` line, `.Matches[0]` throws a null-reference with no explanation. Fix: check the match first and `Write-Error` with a message naming the missing variable.

### Notes
- Verified against current `microsoft/playwright-mcp` docs (Context7): `--secrets <path>` exists in v0.0.84+ (so it is valid for the pinned `0.0.86`), `browser_type` is secret-aware by name, and masking emits `<secret>name</secret>` — all as `docs/MCP.md` describes, including the upstream "convenience, not a security feature" caveat.
- No secret value appears anywhere in the diff; the setup snippet copies from `.env` into the git-ignored file without printing it (checklist 3.2 satisfied). `.gitignore` already covers `.playwright-mcp/`, and the new tests pin both the ignore rule and the absence of tracked files.
- Tests are local-only (a `git` subprocess, skipped when git is missing) — no network, no DB — and both files are well under the size limits; commit prefixes and language comply with rule 7.5.
- The diff does not include the PR description: remember the mandatory "MCP verification" section (checklist 9.1) when opening the PR.
