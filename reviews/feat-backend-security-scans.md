# Review: feat/backend-security-scans

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: usage/rate limit reached) - origin/main...2dfa43b06448 on 2026-12-09 01:03._

### Verdict
`approve with nits`

### Findings
1. **[minor]** scripts/security.ps1:79-141 — rule "a tool that failed is never a pass" (the round-1 fix, SECURITY.md "Reading the results"): `Invoke-Bandit`, `Invoke-Deps` and `Invoke-Infra` run bandit, pip-audit, `npm audit`, trivy and checkov without checking `$LASTEXITCODE` or deleting the old report first. `.security\` persists between runs, so if a tool crashes, `security_report.py` reads the report from the previous run and can report a pass. CI starts from a fresh checkout, so it is not affected. Fix: `Remove-Item` each report file before running its tool, or check the exit code (bandit exits 0 or 1 on success, so treat anything above 1 as a failure). Add the tool name to `$script:failed` when it fails.

2. **[minor]** .github/workflows/security-weekly.yml:76-84 — the redaction step runs `grep -rlF "$SCAN_TOKEN"` and then `grep -rqF`. If `SCAN_TOKEN` were ever empty, `grep -F ""` matches every file. The loop would then rewrite all of them, and the final check would always fail. The token step uses `curl -sf`, so this is unlikely, but the step can be made safe cheaply. Fix: start the step with `[ -n "$SCAN_TOKEN" ] && [ "$SCAN_TOKEN" != null ] || { echo "::error::no token"; exit 1; }`.

3. **[nit]** tests/test_security_report.py — the Trivy parser has no test for a HIGH or CRITICAL vulnerability blocking, or for a `Misconfigurations` result. Trivy is the main gate for dependencies and `infra/`. Fix: add a case for each (HIGH vulnerability → exit 1; misconfiguration → exit 1).

4. **[nit]** scripts/security.ps1:98-103 — `semgrep --baseline-commit` makes semgrep check out the baseline inside the mounted working tree. The script's header only says "commit first". Fix: say in the `.DESCRIPTION` that the tree must be clean, so a user does not run it with uncommitted work.

### Notes
- Every `|| true` in `security.yml` is followed by a `security_report.py` call that exits 2 on a missing report. That matches the AGENTS.md rule against `|| true` on a gate.
- `tests/` is now out of semgrep (`.semgrepignore` and the hook's `exclude`). The deviation is documented, and gitleaks still covers it. The owner should be aware of this reduced coverage.
- semgrep registry rulesets are unpinned. SECURITY.md documents this and the policy for a PR that fails on a newly added rule.
- This review was done from the attached diff. I did not run the workflows, the scripts or the tests.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: usage/rate limit reached) - origin/main...f4a9dbc1fb82 on 2026-12-09 01:05._

### Verdict
changes requested

### Findings

1. **[major]** scripts/security_report.py:`_trivy`/`main` and .github/workflows/security.yml (trivy fs, trivy config steps) — rule: the gate must never pass when a tool did not run. Trivy's `--quiet` plus a failing scan leaves no report; the CI step has no `|| true`, so it fails (fine). But `docker run ... trivy` in `security.ps1` (`Invoke-Deps`/`Invoke-Infra`) records a failed exit through `Test-Ran`, while `Invoke-Report` then reads a report that may be missing and also fails, so the run fails twice but does not stop. This is acceptable, but `Invoke-Bandit` uses `2>$null` on bandit and pip-audit. That hides the crash reason, so the owner sees only "did not run (exit N)" with no cause. Fix: write stderr to `.security\<tool>.err` and print its tail when `Test-Ran` fails.

2. **[major]** .github/workflows/security.yml (bandit step) — rule: security checks are never weakened (`|| true` on a gate). The bandit run has `|| true` after the scan. If bandit crashes with exit 2 (config or parse error) and still writes a JSON file with `errors`, the report catches it. If bandit crashes before writing the output file, the report step fails with exit 2, which is fine. However, a partial crash that writes valid JSON with an empty `errors` list passes silently. Fix: capture the exit code, and fail the step on any exit above 1, as `Test-Ran bandit 1` does in `security.ps1`. CI and local verdicts should match.

3. **[major]** .github/workflows/security.yml (pip-audit, checkov steps) — same rule. `|| true` hides a tool crash, but `security_report.py` rejects a missing report. A crash that leaves a stale or partial valid report cannot happen on a fresh runner. This is acceptable for pip-audit. For checkov, `> .security/checkov.json || true` leaves an empty file on a crash. `load()` raises "empty report", exit 2, so it is caught. No change is needed. Keep this one in mind as a nit: `security.ps1` is stricter than CI (it checks exit codes), so the two disagree on what "tool crashed" means.

4. **[minor]** .github/workflows/security.yml (semgrep job) — the `--baseline-commit` pass runs inside the mounted tree and checks out the baseline. In CI this is the throwaway runner, so it is fine. The `security.ps1` header documents the same behaviour for the local tree, but a dirty tree makes semgrep refuse or lose work. Fix: have `security.ps1` refuse to run `semgrep` when `git status --porcelain` is non-empty, instead of only documenting it.

5. **[minor]** .github/workflows/security-weekly.yml (Redact step) — `grep -rlF "$SCAN_TOKEN" .security/schemathesis api.log` exits 2 if `api.log` is absent; it is suppressed by `|| true`, but then the final `grep -rqF` check could also error on a missing file and be read as "not found". Fix: check that each path exists, or use `--` with `2>/dev/null` and treat only exit 0 as "found".

6. **[minor]** .github/workflows/security-weekly.yml (schemathesis step) — `... | tee ... || true` hides the pipeline's failure, including a crash of the scan itself. This workflow never blocks, but a silent crash yields an empty "green" artifact. Fix: after the step, fail it if `output.txt` has no schemathesis summary line.

7. **[minor]** .github/workflows/security.yml (`code` job, baseline step) — on `push` to `main` with a force-push or a first push, `BEFORE` is all zeros, so `cat-file` fails and `base=""`. Then the whole repo blocks, including old findings, which the docs say is "rare". Fix: say so in `docs/SECURITY.md`, which only describes the normal case.

8. **[nit]** .github/dependabot.yml — `docker-compose` is not a supported `package-ecosystem` value in the schema that I know of (the supported value is `docker`, or `docker-compose` only in newer versions). Fix: confirm against GitHub's current docs, since an invalid value makes the whole file fail to parse and disables every ecosystem in it.

9. **[nit]** scripts/security_report.py:`load` — `at = end + len(text[end:]) - len(text[end:].lstrip())` is hard to read. Fix: `at = end; while at < len(text) and text[at].isspace(): at += 1`.

### Notes
- I did not open the files in the repository, so findings 1–3 are from the diff alone. I did not verify what `docs/REVIEW_CHECKLIST.md` numbers its rules, so the rule references are descriptive and not checklist section numbers.
- Tests cover the report parser well, including BOM input, back-to-back JSON documents, and a failed tool. Nothing tests `security.ps1`, which is where findings 1 and 4 sit.
- Every new `|| true` on a scanner step should be listed in the PR description, since AGENTS.md treats `|| true` on a gate as a violation. Here each one is followed by a report step that fails on a missing or empty file.
- Pinning by digest and SHA is done consistently.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...9e6643470803 on 2026-12-09 01:30._

### Verdict
owner approval

### Reason
Round-3 findings fixed in 113bbb1 (exit-code parity CI/local, no || true on bandit/pip-audit/checkov, stderr shown, clean-tree check, weekly exit check) + 9e66434 Dependabot 7-day cooldown on version updates; reviewed by owner

### Approved commits
- 9e66434 ci: Dependabot cooldown of 7 days on version updates for every ecosystem (security updates are never delayed)
- 113bbb1 fix: review round 3 ÔÇö CI and security.ps1 agree a crashed tool fails (exit code > 1), stderr shown, semgrep needs a clean tree locally, weekly scan judges schemathesis's exit and reads only existing files

### Findings
None.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...e18c4c7f6222 on 2026-12-09 01:45._

### Verdict
owner approval

### Reason
e18c4c7: upload-artifact include-hidden-files for .security/ reports + verdict printed to job log (found on the PR's first Security run); reviewed by owner

### Approved commits
- e18c4c7 fix: upload the .security/ reports (upload-artifact skips dot folders by default) and print each verdict to the job log too

### Findings
None.
