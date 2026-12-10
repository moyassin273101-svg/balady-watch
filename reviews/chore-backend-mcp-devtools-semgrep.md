# Review: chore/backend-mcp-devtools-semgrep

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: no answer within 900 s, opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: GEMINI_API_KEY not set) - origin/main...6a90df848ce6 on 2026-12-10 13:13._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/MCP.md (new "semgrep (CLI, no MCP server)" section) and AGENTS.md (semgrep CLI bullet) — rule 9.1 / 7.2: the two docs describe `security.ps1 -Only semgrep -Baseline origin/main` differently. MCP.md's table says "semgrep CLI on the changed files". AGENTS.md says to run the whole Security workflow's semgrep, which reports on the whole repo and gates only on what the branch adds. `CLAUDE.md` still lists the pre-commit hooks as "gitleaks + ruff + eslint (web/) + file size", with no semgrep, while the new text says the pre-commit hook scans staged files. `.pre-commit-config.yaml` does mention semgrep, so the hook probably exists. Fix: make the three places agree. Reword the table cell to "semgrep: new findings over origin/main", and add semgrep to CLAUDE.md's hook list if the hook is real.

2. **[nit]** .github/pull_request_template.md:30 — rule 9.1: the new checkbox only asks for the command's result. Every other line says what evidence to give. Fix: name the evidence, for example "ERROR findings: none, or the false positive explained per `docs/SECURITY.md`".

3. **[nit]** docs/MCP.md ("Which tool verifies what" table) — duplicates the AGENTS.md "MCP workflow" and will drift. The table already differs from AGENTS.md: it lists "Context7" before coding for a `web/` screen, and GitHub MCP after push for every row. Fix: link to AGENTS.md instead of repeating the rules, or state that AGENTS.md wins.

4. **[nit]** CLAUDE.md, "MCP use is part of done" bullet — the line is now over 100 columns, while the rest of the file wraps at about 95. Fix: re-wrap.

### Notes
- `.mcp.json` mirrors the Playwright entry (pinned 1.16.0, `--isolated`, `--headless`, one allowed pattern per origin). Telemetry and CrUX are off through both a flag and an env var. No secrets or variable values are present.
- MCP.md says "Nothing leaves this machine". Please confirm that chrome-devtools-mcp 1.16.0 makes no npm update-check request at startup. If it does, disable it or say so in the "What leaves this machine" column. I could not verify this from the diff.
- I did not check the MCP.md claims "verified with Chrome 158" or "`--allowedUrlPattern` needs Chrome 149+" against anything. The PR's MCP verification section should record that evidence.
- No code, API, schema or migration changes, so the checklist sections on correctness, tenancy, migrations, openapi and tests don't apply. The `security.ps1` flags `-Only` and `-Baseline` exist as documented.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a97b2a1e3c91 on 2026-12-10 13:18._

### Verdict
approve with nits

### Findings
1. **[nit]** AGENTS.md:177 and docs/MCP.md:191 — rule 1.1 / 9.1: the new instruction `powershell -File scripts/security.ps1 -Only semgrep -Baseline origin/main` omits that `security.ps1` refuses to run on a dirty tracked tree (`git status --porcelain --untracked-files=no` → "semgrep not run", `exit 1`) and that its baseline pass checks out the baseline commit inside the working tree. An agent that follows "before the review round" while still holding uncommitted edits gets a "semgrep not run" failure that is not about findings. Fix: add "commit or stash first (the script needs a clean tree)", as `docs/SECURITY.md` and the script docstring already say.

2. **[nit]** docs/MCP.md:79 — rule 1.1: "one per origin, Chrome 149+" is an unverified factual claim about the requirement for `--allowedUrlPattern`; the allowlist is implemented with the URLPattern API in the MCP server, and round 1 already noted it could not be checked. Fix: name where the "Chrome 149+" requirement comes from, or drop the version parenthetical.

### Notes
- Checked against current `chrome-devtools-mcp` docs: `--isolated`, `--headless`, `--no-usage-statistics`, `--no-performance-crux`, `--allowedUrlPattern` (camelCase alias of `--allowed-url-pattern`), `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS` and `CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS` all exist and disable exactly what the docs say; the "Nothing leaves this machine" claim holds for the server itself.
- The two fix commits (9423908, a97b2a1) resolve all four round-1 items: the semgrep wording now matches in AGENTS.md / MCP.md / CLAUDE.md, the PR-template checkbox names its evidence, the MCP.md table says AGENTS.md wins, and the CLAUDE.md bullet is re-wrapped.
- Pre-commit genuinely runs semgrep 1.188.0 (`frozen: v1.188.0`, ERROR + `--error`) and bandit 1.9.4, so the new CLAUDE.md hook list is accurate; `security.ps1` adds `p/docker-compose`/`p/github-actions`, matching the "wider rule set" wording. All changed files (`AGENTS.md`, `CLAUDE.md`, `.mcp.json`, `.github/`, `docs/`) are in Claude Code's ownership area.
- Docs/config only: correctness, tenancy, migrations, openapi and tests sections do not apply. Make sure the PR body's own "MCP verification" section records the 2026-12-10 Chrome run (example.com blocked, local API loaded, "turning off usage statistics") as evidence, since that is what the new checkbox asks submitters for.
- Minor redundancy, not a finding: usage statistics are disabled twice (`--no-usage-statistics` plus `CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1`); harmless and consistent with the tool's docs.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...06048f623ec8 on 2026-12-10 13:34._

### Verdict
approve with nits

### Findings
1. **[nit]** docs/MCP.md:195 — rule 1.1: the baseline pass checks out the **merge base** with `origin/main` (`security.ps1` derives it with `git merge-base`), not `origin/main` itself; the wording misleads when `main` has advanced. Fix: say "checks out the merge base with `origin/main` inside the working tree".
2. **[nit]** AGENTS.md:176-177 — rule 1.1: "the script refuses a dirty tree" is imprecise; `security.ps1` only refuses a dirty **tracked** tree (`git status --porcelain --untracked-files=no`), as docs/MCP.md correctly says. Fix: use "dirty tracked tree" here too.

### Notes
- Docs/config only: no code, API, schema, migration or test changes, so those checklist sections do not apply. The `-Only`/`-Baseline` flags and the semgrep rule sets in `security.ps1` match the new instructions.
- The round-1/round-2 nits are addressed: AGENTS.md, CLAUDE.md and docs/MCP.md now agree on the semgrep wording and the pre-commit hook list, the PR checkbox names its evidence, and the clean-tree/Chrome 149+ points are covered.
- The PR body's "MCP verification" section should record the 2026-12-10 Chrome run (example.com blocked, local API loaded, "turning off usage statistics") and the semgrep result, as the new template checkbox asks.
