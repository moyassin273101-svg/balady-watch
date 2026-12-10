# Review: chore/backend-playwright-secrets

**Reviewed by:** round 1: opencode (opencode/mimo-v2.6-flash-free); round 2: opencode (opencode/mimo-v2.6-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to opencode/mimo-v2.6-flash-free:** opencode/deepseek-v4.1-flash-free: no answer within 900 s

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

## Round 2

_Reviewer: opencode (opencode/mimo-v2.6-flash-free; after opencode/deepseek-v4.1-flash-free: no answer within 900 s) - origin/main...f185610cc115 on 2026-12-10 15:57._

### Verdict
approve with nits

### Findings
1. **[minor]** scripts/setup-dev.ps1:30-45 — rule 8.1: the fix commit (`b9d6308`) adds the secrets-file creation logic, but no regression test covers it; `tests/test_mcp_config.py` only pins `.mcp.json` and the git-ignore rules, so a future edit can silently break the "fresh clone starts Playwright MCP" guarantee. Fix: factor the block into a small standalone helper (e.g. `scripts/make-pw-secrets.ps1`) that takes a root path, and add a pytest that runs it against a temp dir with/without `.env` and asserts the file is created, contains only `KC_DEMO_PASSWORD=…`, or is empty — without touching `git config` or `pre-commit`.
2. **[minor]** scripts/setup-dev.ps1:36-44 — rule 1.2: when `.env` is absent or has no non-empty `KC_DEMO_PASSWORD`, an empty `secrets.env` is written and the script prints only the success line ("Created … restart Claude Code"). Nothing tells the owner the password was not copied, and the documented agent flow then types the literal string `KC_DEMO_PASSWORD` into the sign-in field, which fails as a wrong password with no clue why. Fix: `Write-Warning "No KC_DEMO_PASSWORD found in .env; .playwright-mcp/secrets.env was created empty — demo sign-in will not work until you re-run setup."` when `$line` is empty.
3. **[nit]** scripts/setup-dev.ps1:37-38 — rule 1.1 (edge cases): the regex copies the value verbatim, so a quoted entry (`KC_DEMO_PASSWORD="…"` or `'…'`) is written with its quotes into `secrets.env`, unlike python-dotenv (`schemathesis_local.py` uses `dotenv_values`) and docker-compose, which strip them — Playwright may then type the quotes as part of the password. Fix: strip one pair of surrounding matching quotes (and stop at an unquoted ` #`) so the copied value matches dotenv semantics.

### Notes
- Round 1 of this review (`reviews/chore-backend-playwright-secrets.md`) found the missing setup step and the unguarded `.Matches[0]`; both are addressed in `b9d6308`/`f185610`, and the two new tests pin the `--secrets` flag and the ignore/untracked guarantees.
- No secret value appears anywhere in the diff; `KC_DEMO_PASSWORD` is only referenced by name, and the copy path never prints it (checklist 3.2 satisfied). `.gitignore:27` already covers `.playwright-mcp/`.
- All changed files (`.mcp.json`, `AGENTS.md`, `docs/`, `scripts/`, `tests/`) are inside the Claude ownership area; file sizes are well within limits; commits follow conventional prefixes in English.
- The claims about `--secrets` (flag exists in the pinned `@playwright/mcp@0.0.86`, secret-by-name in `browser_type`, `<secret>name</secret>` masking, "convenience not a security feature") were verified against upstream docs in round 1 and match `docs/MCP.md`.
