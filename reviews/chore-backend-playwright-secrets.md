# Review: chore/backend-playwright-secrets

**Reviewed by:** round 1: opencode (opencode/mimo-v2.6-flash-free); round 2: opencode (opencode/mimo-v2.6-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...428483085a9d on 2026-12-10 16:05._

### Verdict
changes requested

### Findings
1. **[major]** `scripts/playwright_secrets.ps1:18` (with `.mcp.json:16-17`) — rule 3.2 / AGENTS.md "Review gate": the change duplicates `KC_DEMO_PASSWORD` into `.playwright-mcp/secrets.env`, but the reviewer sandboxes only deny `.env`. The Claude reviewer's deny list in `scripts/review.ps1:306` is `./.env`, `./.env.*`, `**/.env`, `**/.env.*` — none match `.playwright-mcp/secrets.env` — and `claude -p` runs with `Read,Grep,Glob`, so it can read the new file. A prompt-injected instruction inside a diff could make the reviewer include the value in its answer, which is then written to `reviews/<branch>.md`, committed and pushed, defeating the "secrets never reach an external reviewer model" control. Fix: add `Read(**/.playwright-mcp/**)` and/or `Read(**/secrets.env)` to the Claude deny list, make the opencode `read` rule in `.opencode/agents/reviewer.md:10-14` explicitly deny `.playwright-mcp/**` too, and extend the "never read `.env`" line in `scripts/review_prompt.md:8`.

2. **[nit]** `tests/test_mcp_config.py:49` — rule 1.2: `make_secrets()` calls `.read_bytes()` before the test asserts `returncode == 0`, so a helper regression that fails before writing the file raises `FileNotFoundError` (a test *error*) instead of a clear assertion. Fix: check `result.returncode` / `Path.exists()` first, then read.

3. **[nit]** `scripts/playwright_secrets.ps1:35-37` — rule 1.1: the helper strips an inline comment only at `" #"`, but Playwright MCP loads `--secrets` with `dotenv.parse`, which starts an unquoted comment at the first `#` and trims unquoted whitespace. A user-set password such as `ab#cd` (or one with leading/trailing spaces) is written unquoted and then read back truncated/trimmed, so the browser types a different password. Impact is low because `infra.ps1` generates `[A-Za-z0-9]` passwords. Fix: write the parsed value quoted/escaped (dotenv accepts quotes), or cut unquoted values at the first `#`.

4. **[nit]** `scripts/setup-dev.ps1:31-33` — rule 3.2 / 1.2: the `git check-ignore` guard runs *after* the helper writes the secret, so if `.gitignore` ever loses `.playwright-mcp/`, the script errors but leaves the plaintext secret in a path git no longer ignores. Fix: check `git check-ignore` before writing, or delete the file on failure.

### Notes
- Round-2 findings are addressed: the copy logic is now a standalone tested helper, the empty-file case warns, and surrounding quotes are stripped.
- The helper is exercised locally only (PowerShell + git subprocesses, skipped when absent), no network/DB; `test_mcp_config.py` is 84 lines and the script 48, both well under the limits.
- No real secret appears in the diff; tests use dummy values and `.gitignore:27` already covers `.playwright-mcp/`.
- Commit prefixes/language are compliant, and the change is within the backend ownership area.
- The diff does not include the PR description: remember the mandatory "MCP verification" section (checklist 9.1) when opening the PR.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...ec1509835504 on 2026-12-10 16:14._

### Verdict
owner approval

### Reason
round-3 fixes: reviewers denied .playwright-mcp/ (accb710), quoted secrets value + gitignore check first (ec15098); 912 tests pass

### Approved commits
- ec15098 fix: the secrets file is written quoted (Playwright reads back # and spaces exactly) and only after git-ignore is confirmed; the helper test asserts the file before reading it
- accb710 fix: the AI reviewers may not read .playwright-mcp/ (the demo password copy, screenshots): Claude deny list, OpenCode read rule, review prompt

### Findings
None.
