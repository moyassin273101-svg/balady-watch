# Review: chore/backend-mcp-devtools-semgrep

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: no answer within 900 s; opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); gemini/gemini-3.8-flash: GEMINI_API_KEY not set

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
