---
name: ci-and-ruleset
description: Change a GitHub Actions workflow, a CI job, a path filter or anything the main ruleset protect-main depends on - the 7 required check names that must never be renamed or skipped, public-repo workflow rules, and how to read a red check.
---

# CI and the `protect-main` ruleset

`main` has the GitHub ruleset **`protect-main`** (owner setting). It requires these seven
checks on every PR; the names are the job names, character for character:

| Required check | Workflow / job |
|---|---|
| `Backend (unit tests + API contract)` | `ci.yml` / `backend` |
| `Review gate (independent review or owner approval covers the PR head)` | `ci.yml` / `review-gate` |
| `Secrets scan (gitleaks, full history)` | `ci.yml` / `secrets` |
| `Web (lint + build)` | `ci.yml` / `web` |
| `Security - code (semgrep, bandit)` | `security.yml` / `code` |
| `Security - infra (trivy config, checkov)` | `security.yml` / `infra` |
| `Security - dependencies (pip-audit, pnpm audit, trivy fs)` | `security.yml` / `dependencies` |

## Rules
- **Never rename a required job** and never change its `name:` text (a tool name in the
  parentheses included) without telling the owner first: the ruleset would wait forever for
  the old name and block every PR.
- **Never skip a whole workflow**: no `paths:` / `paths-ignore:` / `branches:` filter on the
  `pull_request` trigger of `ci.yml` or `security.yml`, and no job-level `if:` on a required
  job that could skip it on a PR. A required check must report on every PR.
- **Path filters live inside jobs:** skip steps inside a job, or gate a non-required job on
  the `changes` job (`scripts/ci_paths.py`, the base branch's copy), as "Backend -
  integration" and "Infra" do. A filter fails open: an unknown path or an error runs the job.
- Not required, do not make them required without the owner: "Changed paths", "Backend -
  integration", "Infra", "Type check" (mypy against `scripts/mypy_baseline.json`; owner decides after the
  demo), "New dependencies are vetted", "PR-Agent", the Dependabot status.
- `tests/test_public_repo_workflows.py` pins the names and these rules; update it in the same
  PR as an agreed change.

## Public repository (every workflow)
- `pull_request`, never `pull_request_target`; top-level `permissions: contents: read`.
- No `${{ ... }}` inside a `run:` script: pass values through `env:` and read `"$VAR"`.
- No secret reaches a fork's run; comment commands only from OWNER/MEMBER/COLLABORATOR.
- Actions pinned by commit SHA, images by digest. A new workflow gets a row in the table in
  `docs/SECURITY.md` "Public repository".
- One run per PR: `concurrency` on `github.ref` with cancel-in-progress for PRs.

## A red check
Read the failing job's log (GitHub MCP, or `gh run view <id> --log-failed`) and fix the
cause yourself; never report "CI is red, please check". Never make it green by weakening the
check (`|| true`, a lowered severity, a removed step). "Dependency vetting" runs the base
branch's script at the event's `base.sha`: after a fix lands on `main`, the PR needs a new
event (a push or a branch update), not a plain re-run.

A workflow, hook or gate change is a security control: non-Claude review round, no owner
approval (skill `review-round`). The owner merges; agents never do.
