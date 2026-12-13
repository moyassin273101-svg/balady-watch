---
name: security-checks
description: Run and read the static and dynamic security tools locally (scripts/security.ps1 - semgrep against a baseline, bandit, pip-audit, pnpm audit, trivy, checkov, schemathesis), fix a red Security job, and mark a false positive with its reason.
---

# Security checks (tools)

Reference: `docs/SECURITY.md` (what each tool checks, versions, what blocks, the weekly scan).
This skill is the tools; Claude's own pass over the diff is the skill `pr-security-review`.

## Run
```powershell
powershell -File scripts/security.ps1                                   # everything CI runs (Docker needed)
powershell -File scripts/security.ps1 -Only semgrep -Baseline origin/main   # before every review round
powershell -File scripts/security.ps1 -Only semgrep,deps
powershell -File scripts/security.ps1 -Only schemathesis               # API fuzzing; needs infra.ps1 up
pre-commit run --all-files                                             # the hooks on every file
```
- Reports land in `.security\` (git-ignored). Exit 1 when something blocks.
- **semgrep needs a clean tree** (commit or stash): the baseline pass checks out the baseline
  commit. It reports on the whole repo and fails only on ERROR findings the branch adds.
- **A tool that did not run is a failure, never a pass** (`<tool> did not run`, with the last
  lines of `.security\<tool>.err`). Fix the tool; do not read an empty report as clean.
- **schemathesis** runs against an API on its own SQLite file and port 8765 with the offline
  extractor; your database is untouched. Expected result: no ST101/ST103/ST108. Stop the
  infra afterwards if you started it.

## What blocks
| Tool | Blocks on |
|---|---|
| semgrep | ERROR the change adds (pre-commit: staged files) |
| bandit | Medium+ severity with Medium+ confidence in changed files |
| pnpm audit (`web/pnpm-lock.yaml`) | high, critical |
| trivy fs / config | HIGH, CRITICAL |
| pip-audit, checkov | never (report only; trivy gates the same packages) |

## A red Security job on the PR
Open the job's summary (one table per tool), then its log through the GitHub MCP. Fix it
yourself. A vulnerable dependency: bump it (or wait for Dependabot's PR); with no fix yet,
write the advisory id and why it is not reachable under "Remaining review findings".

## False positives
Mark the flagged line, with the rule and the reason on the same line; list every new marker
in the PR description. A bare marker is rejected in review.
```python
# nosemgrep: <rule-id> - <why>
x = f()  # nosec B701 - <why>
```
```ts
el.innerHTML = trusted; // nosemgrep: <rule-id> - <why>
```

## Never
- Disable a rule for the repo, lower a severity, remove a hook, add `|| true` to a gate, or
  use `--no-verify` to get a change through. Offline and the semgrep hook fails: commit when
  you are back online.
- Send code to an outside service: semgrep CE runs without login or metrics, checkov with
  `--skip-download`.
- Paste a token, password or `.env` value from a report into the PR.

A change to these tools, the hooks, the workflows or a reviewer's permissions is a security
control: it needs a non-Claude review round and no owner approval (skill `review-round`).
