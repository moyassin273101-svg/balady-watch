# Review: docs/backend-slim-instructions

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...bb40733c9882 on 2026-12-13 10:47._

### Verdict
changes requested

### Findings
1. **[major]** `.claude/skills/api-change/SKILL.md:3` (same defect at `.claude/skills/security-checks/SKILL.md:3` and `.claude/skills/new-migration/SKILL.md:3`) — rule 1.1: the `description:` is an unquoted YAML plain scalar containing `": "` (`schema: /api/v1`, `scripts/security.ps1: semgrep`, `constraint: write`). A standard YAML parser rejects this ("mapping values are not allowed here"), and Claude Code parses skill frontmatter as YAML, so these three skills can fail to load or get a truncated description — while the new gate reports "skills valid". `scripts/instruction_files.py` matches `^(name|description):\s*(.*)$` with a regex and never validates YAML, so both the pre-commit hook and `tests/test_instruction_files.py::test_the_repository_passes` pass anyway. Fix: quote each description (or replace `": "` with `" - "`), and make `instruction_files.py` validate real frontmatter (parse it, or at least reject an unquoted `": "` / require quoting) with a regression test for a `description: a: b` case.

2. **[minor]** `AGENTS.md:78` and `docs/REVIEW_GATE.md:59-61` — rule 1.1: the enumerated pre-commit hook list ("gitleaks, semgrep, bandit, ruff, eslint, file size") omits the new `instruction-files` hook this same PR adds (`.pre-commit-config.yaml`), which is the guard that keeps CLAUDE.md/AGENTS.md within 120 lines and the skills valid. A reader of the always-loaded file will not know the hook exists. Fix: add `instruction-files` to both lists.

3. **[nit]** `docs/SECURITY.md:44` — rule 1.2: the newly added "What each rule means" table says rule 8 is enforced by "— (body caps only today)", contradicting the status table on line 25 that lists the `api/ratelimit.py` per-user/per-IP limits as done ("partial"). The row is confusing next to the current status. Fix: point row 8 at `api/ratelimit.py` (partial), or drop the duplicated table.

4. **[nit]** `docs/REVIEW_GATE.md:71` — the text says `review.ps1` reviews `git diff main...HEAD`, but the actual command (and the `review-round` skill) uses `origin/main...HEAD`; also line 61 says `("File size" above)` although that heading lives in `AGENTS.md`, not above in this file. Fix: align both references.

### Notes
- This diff changes security controls (CI, pre-commit hook, `scripts/review.ps1`, `scripts/security.ps1`, `.pr_agent.toml`): per `AGENTS.md` it needs a non-Claude round and no owner approval — this review supplies the non-Claude part; make sure the PR body carries "Security review (Claude, extra layer)" and "MCP verification" (checklist §10.3, §9.1).
- The pnpm-audit change in `scripts/security.ps1` reads correctly: exit 0/1 still reaches `Invoke-Report`, and a crash code, empty output or missing `corepack` is converted to a failing `Test-Ran` (a negative exit code is normalised to 127 so `-gt 1` catches it); the new test guards the shape.
- The added SSH-key deny patterns in `scripts/review.ps1` match what `.opencode/agents/reviewer.md` already denies (`*id_rsa*`, `*id_ed25519*`), so the "as the opencode agent" parity claim holds.
- The feature-handoff backfill `docs/features/case-detail.md` matches the code I spot-checked (`api/cases.py` `require("cases","read")` + `limit` 1–200/50, `api/robots.py:169` `/cases/{id}/robot-runs` guard and 404 text).
- Consider parsing skill frontmatter with a YAML library in `instruction_files.py`; that single change would also make finding 1 detectable in CI.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...93beeb62e18a on 2026-12-13 11:17._

### Verdict
approve

### Findings
None.

### Notes
- Refactoring `AGENTS.md` (118 lines) and `CLAUDE.md` (104 lines) under the 120-line ceiling while moving procedures to `.claude/skills/` and reference text to `docs/` is well-structured and thoroughly covered by `scripts/instruction_files.py` and `tests/test_instruction_files.py`.
- Adding `instruction-files` to both `.pre-commit-config.yaml` and the CI `ci.yml` backend job ensures line limits and skill metadata validation are continuously enforced.
- The security hardening in `scripts/review.ps1` denying SSH key paths (`*id_rsa*`, `*id_ed25519*`) for `claude -p` and the fail-loud handling of `pnpm audit` in `scripts/security.ps1` properly close potential review/scan blind spots.
- The reference documentation additions (`docs/CODE_RULES.md`, `docs/LAYOUT.md`, `docs/REVIEW_GATE.md`, `docs/COMMANDS.md`) and feature handoff example (`docs/features/case-detail.md`) accurately preserve previously dispersed requirements without loss of specification.
