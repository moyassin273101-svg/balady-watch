# Review: feat/backend-security-scans

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...9687ea784bc7 on 2026-12-09 00:53._

### Verdict
`changes requested`

### Findings
1. **[major]** .github/workflows/security.yml:97, scripts/security.ps1 (Invoke-Deps), scripts/security_report.py `_npm` — rule 1.2: the npm audit gate can pass without having scanned anything. The step runs `npm audit --json ... || true`. When the registry is unreachable or the lockfile is unusable, npm prints `{"error": {...}}` or `{"message": ...}` with no `vulnerabilities` key. `_npm` then returns 0 findings and the gate reports "no blocking finding". This contradicts the report script's own promise that a tool that did not run is not a pass. Fix: in `_npm`, raise `ValueError` when the document has an `error` key, or has neither `vulnerabilities` nor `metadata`. Add a test with `{"error": {"code": "ENOTFOUND"}}` that expects exit 2. Do the same for semgrep's JSON `errors` list: a rule or parse error currently produces a silent green result.

2. **[minor]** .pre-commit-config.yaml (bandit hooks), AGENTS.md "Security checks", docs/SECURITY.md table, scripts/security.ps1 header — rule 1.1: bandit runs only in pre-commit and `security.ps1`, never in the Security workflow. A Medium+ bandit finding therefore cannot turn the PR's Security job red, and "the owner does not merge a red Security job" does not cover it. `security.ps1` says it has the "Same tools, versions and verdicts as security.yml", which is untrue for bandit. Fix: add a bandit step to the `semgrep` job or a new job (pinned version, `-ll -ii` on `app api agents workflows`), or state the gap plainly in AGENTS.md and the `security.ps1` header.

3. **[minor]** .semgrepignore — rule 1.1: once a repo has a custom `.semgrepignore`, semgrep no longer applies its built-in defaults, which skip `tests/` among other paths. The file lists only `.venv/`, `node_modules/` and similar, so `tests/` and the fixtures now get scanned. A test file touched later (for example a fake secret or `verify=False` in a fixture) can then produce an ERROR that blocks the PR and the commit. Fix: add `:include .semgrepignore`-style defaults, or explicitly add `tests/`, `.git/` and `reviews/`, or document that tests are scanned on purpose.

4. **[minor]** .github/workflows/security-weekly.yml:64–72 — rule 3.2: the token goes on the `docker run` command line as `-H "Authorization: Bearer $SCAN_TOKEN"`. It is masked in the runner log, but schemathesis prints reproduction commands, and `--report junit` can embed request headers. The "No token in the artifacts" guard only fails the job, so the whole report is lost when it fires. Fix: confirm that schemathesis sanitizes `Authorization` (it should by default; add `--sanitize-output` or the v4 equivalent explicitly). Otherwise pass the header through a file or env var, and redact the files instead of dropping the whole artifact.

5. **[nit]** .pre-commit-config.yaml, docs/SECURITY.md — the docs say "Everything is pinned" and give the Trivy action hijack as the reason, but the pre-commit `rev:` values (semgrep, bandit, gitleaks) are tags, which are movable. Fix: pin the revs by SHA (`rev: <sha>  # v1.188.0`) or reword the claim.

6. **[nit]** docs/SECURITY.md — the semgrep hook needs network on every commit to download rules. An offline commit then fails, which is exactly when someone is tempted to use `--no-verify`. Fix: add a line saying what to do when offline (run the commit with network or ask the owner), not a bypass.

### Notes
- I did not check the weekly workflow's `shell: pwsh ./scripts/infra.ps1 up` on `ubuntu-latest`. Confirm that script has no Windows-only paths, with one manual "Run workflow" before merge.
- A PR that adds semgrep `# nosemgrep` markers must list them in its description (AGENTS.md); this PR adds none.
- Trivy's `fs` scan skips npm devDependencies by default; `npm audit` covers them and also blocks on dev-only advisories. That is a design choice worth keeping in mind.
- The tests cover the parsers and the exit codes well. They do not cover `security.ps1` or the workflow YAML, so the first CI run is the real test.
