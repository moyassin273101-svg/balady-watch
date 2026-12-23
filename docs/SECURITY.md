# Security checks

Static and dependency security checks are part of the review gate (`docs/REVIEW_GATE.md` "Security checks"; how to run them: skill
`security-checks`).
They run on this machine and inside GitHub's runners only: **no tool sends code to an outside
service**. semgrep CE runs without login and with `--metrics=off` (it downloads its rules from
the Semgrep registry; it uploads nothing), checkov runs with `--skip-download`, and the other
tools only download vulnerability databases.

## The 12 rules

AGENTS.md "Security non-negotiables" lists the rules, one line each; this section has their
status, their meaning here and what enforces each one.
Status on `chore/backend-security-rules` (2026-12-10):

| # | Rule | Status | Evidence | Open item |
|---|------|--------|----------|-----------|
| 1 | Never trust user input | done | Pydantic limits (`DbId`, `max_length`, `extra="forbid"` on the robot registry); upload content/size checks; body caps on anonymous routes (`api/limits.py`); schemathesis weekly; mass-assignment tests (`tests/test_authz_scope.py`) | none |
| 2 | Authorization never by hiding buttons | done | every API call checked server-side (rule 3); `web/` hides only for comfort | none |
| 3 | Authorization in the backend on every operation | done | `tests/test_route_guards.py`: 41 routes, all guarded except the 4 in `PUBLIC` (robot callbacks: run token; tab beacon: launch token), which are tested to refuse without their token | none |
| 4 | No DB superuser in the app | **open** | the local compose `POSTGRES_USER` is the image's superuser and the app uses it | db-security: app role without superuser/createrole/ownership, migrations as a separate owner role |
| 5 | No plain-text passwords | done | no password column; the three token columns are SHA-256 (`tests/test_secrets_at_rest.py`, hash behaviour in `test_robots.py`, `test_human_tasks_api.py`); demo password never logged | none |
| 6 | No secrets in git | done | gitleaks in pre-commit and CI (full history, `fetch-depth: 0`); `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, SSH keys git-ignored and none tracked (`tests/test_secrets_in_git.py`) | none |
| 7 | TLS | partial | `check_https()` refuses plain HTTP web origins and robot callback URL in production | containers/production: TLS for Postgres (`sslmode=verify-full`), SMTP, Keycloak, S3; HSTS at the proxy |
| 8 | Rate limits | partial | `api/ratelimit.py`: per (tenant, user) after sign-in, per client address for failed sign-ins, the beacon and robot callbacks; LLM upload 10/min per user and 100/day per tenant; 429 + `Retry-After`; X-Forwarded-For only behind `RATE_LIMIT_TRUSTED_PROXIES` (`tests/test_rate_limit.py`); body caps (`api/limits.py`) | production: shared store or reverse-proxy limit when the API runs several processes (docs/DECISIONS.md 2026-12-11) |
| 9 | No stack traces | done | `api/failsafe.py`: 500 = `{"detail": <Arabic>, "request_id"}`, trace logged once, redacted; `debug=False`; docs off in production (`tests/test_internal_errors.py`) | none |
| 10 | Log sensitive operations | done | `audit_log` (append-only) for every sensitive operation: cases, tasks and approvals, robot runs, documents, licenses and imports, users/roles, robot registry, portal accounts, demo data; each row has who, what, tenant, UTC time, outcome and request id; a signed-in user's 403 is an `access.denied` row; a new changing route fails `tests/test_audit_api.py` until it is audited (coverage table: `docs/AUDIT.md`). Every log line carries the request id, tenant and internal user id, with secrets redacted (`app/logging_setup.py`, `tests/test_logging.py`); one access line per request, refusals (401/403/429) included; the id reaches Temporal activities | owner decisions listed in `docs/AUDIT.md` "Open" (`agent_steps` append-only, retention, read filters) |
| 11 | Vet dependencies | done | `docs/DEPENDENCIES.md`; PR template "New dependency"; `dependency-vetting.yml` fails a PR whose new direct dependency is not vetted in its body | none |
| 12 | Test unauthorized access | done | `tests/test_authz_matrix.py`: 37 routes × 13 callers (9 roles, no role, no token, expired, inactive) = 481 checks; `tests/test_authz_scope.py`: branch scope, tenants, mass assignment | none |

**What each rule means here and what enforces it** (moved from `AGENTS.md`, which keeps one
line per rule). "Completed by" names the work that closes the rule; "this PR" is
`chore/backend-security-rules` (2026-12-10).

| # | Rule | What it means here | Enforced by | Completed by |
|---|------|--------------------|-------------|--------------|
| 1 | Never trust user input | Pydantic models with limits on every body/parameter (`DbId`, `max_length`), uploads checked by content and size, body caps on the anonymous routes, no raw SQL or paths from input | FastAPI 422s, `api/limits.py`, `app/services/documents.py`, semgrep/bandit | this PR |
| 2 | Never rely on hiding buttons for authorization | `web/` may hide a button, but the API refuses the call on its own | route guard test, authorization matrix | this PR |
| 3 | Check authorization in the backend on every operation | every route depends on `require()`/`require_global()`/`get_principal` and narrows with `branch_scope`; out-of-scope objects are 404 | `tests/test_route_guards.py` (fails on a new unguarded route), `tests/test_authz_scope.py` | this PR |
| 4 | Never use a DB superuser in the app | the API and worker connect as a role that owns no database and cannot create roles; migrations run as a separate owner role | — (today the local compose user is the image's superuser) | db-security |
| 5 | Never store passwords in plain text | no password column at all (Keycloak owns them); tokens stored as SHA-256 only | `tests/test_secrets_at_rest.py` | this PR |
| 6 | No secrets in git | secrets in env only; `.env`, keys and certificates git-ignored | gitleaks pre-commit + CI full history, `tests/test_secrets_in_git.py` | this PR |
| 7 | Use TLS | every URL outside localhost is HTTPS (web origins, robot callbacks today; DB, SMTP, Keycloak, S3 next) | `check_https()` at API startup in production | containers/production |
| 8 | Rate limits | per-user and per-IP limits on the API, stricter on login-adjacent, upload and anonymous routes | `api/ratelimit.py` (partial: see the status table above) | api-hardening |
| 9 | Never expose stack traces | an uncaught error is a 500 with an Arabic message and a request id; the trace goes to the log, redacted; docs off in production | `api/failsafe.py`, `tests/test_internal_errors.py` | this PR |
| 10 | Log sensitive operations | every sensitive operation writes `audit_log` (append-only) with who, what, tenant, UTC time, outcome and request id; a signed-in user's 403 is an `access.denied` row (`docs/AUDIT.md`) | `app/services/audit.py`, `api/audit_denied.py`, `tests/test_audit_api.py` (a new changing route fails until it is audited), `tests/test_audit_coverage.py` | api-hardening part 4 |
| 11 | Vet dependencies before adding them | `docs/DEPENDENCIES.md` checklist in the PR body | "Dependency vetting" workflow (`scripts/dependency_gate.py`) | this PR |
| 12 | Test unauthorized-access scenarios | every route × every role (+ no token, expired, inactive, no role), branch scope, tenants, mass assignment | `tests/test_authz_matrix.py`, `tests/test_authz_scope.py` | this PR |

When a new route, role or resource is added, the matrix derives its expectations from
`app/authz.py` POLICY: a new route needs no new test to be covered, but a route that only
`get_principal` guards must narrow its data itself and gets a scope test.

**Out of scope or tenant = 404.** An object of a branch outside the caller's scope, or of
another tenant, answers 404 with the same Arabic message as a missing one, so its existence
does not leak. 403 means the caller's role lacks the action altogether (POLICY).

**Interactive docs in production: off.** `/docs`, `/redoc` and `/openapi.json` are not
served when `APP_ENV=production` unless `API_DOCS=on` (for a staging that needs them).
`web/` builds from the committed `openapi.json`, not the live endpoint, so nothing depends on
them. Protecting them behind a sign-in was rejected: the Swagger UI would need its own OIDC
client, and the contract is already in the repository.

## Security domains beyond the 12 rules

| Domain | Status | Evidence |
|---|---|---|
| **Recovery** (backup and restore) | Local: implemented and verified. Production: design only (provider deferred by the owner) | `docs/RECOVERY.md`. `scripts/backup.ps1`: online `pg_dump -Fc` of the app and Keycloak databases and the `documents` bucket, age-encrypted, outside the repository, SHA-256 manifest, 14-day retention. `scripts/restore.ps1`: restore into throwaway databases as an unprivileged role (a backup folder is not signed: `docs/RECOVERY.md` "Trust"), row counts and Alembic revision compared with the manifest, API smoke; the live database only with `-Target live`, a typed confirmation and never when `APP_ENV=production`. Tests: `tests/test_backup_core.py` (unit), `tests/test_backup_restore_pg.py` (integration, CI). Run of 2026-12-13: backup 10 s / 756 KB, `RESTORE CHECK PASSED` in 16 s. Open: scheduled task and off-machine copy are owner steps; no drill of a full live restore yet |

## Where each check runs

| Tool (version, licence) | Checks | pre-commit | CI on every PR and `main` | Blocks |
|---|---|---|---|---|
| semgrep CE 1.188.0 (LGPL-2.1; rules: Semgrep Rules License v1.0) | code patterns: `p/python`, `p/typescript`, `p/owasp-top-ten`; in CI also `p/docker-compose` (infra/docker-compose.yml) and `p/github-actions` | staged files | whole repo (report) + what the change adds | ERROR (= High) |
| bandit 1.9.4 (Apache-2.0) | Python security smells in `app/ api/ agents/ workflows/` | staged files | all four folders (report) + the files the change touches | Medium+ severity **and** Medium+ confidence (`-ll -ii`), in staged / changed files; the rest is printed |
| pip-audit 2.10.1 (Apache-2.0) | the platform's Python packages, as installed, against the PyPI advisory DB | | yes | never: PyPI advisories carry no severity (trivy fs gates the same packages) |
| pnpm audit (the pnpm pinned in `web/package.json`, through corepack, with Node 22) | `web/pnpm-lock.yaml` against the GitHub advisory DB | | yes | high, critical |
| trivy 0.77.0 (Apache-2.0) | `fs`: Python + npm packages (`pnpm-lock.yaml`); `config`: Dockerfile/Kubernetes/Helm/Terraform in `infra/` | | yes | HIGH, CRITICAL |
| checkov 3.4.14 (Apache-2.0) | infrastructure as code in `infra/` | | yes | never: severities need a Prisma Cloud key (that would send data out) |
| schemathesis 4.35.2 (MIT) | fuzzes every endpoint of `openapi.json` against a running API | | weekly | never (artifact) |
| schemathesis 4.36.5 (MIT, Python package, dev extra) | property-based tests of `openapi.json` against the app in-process (`tests/test_api_fuzz.py`) | | yes (quick subset in `pytest`) | any failure |
| ZAP 2.17.1 (Apache-2.0) | baseline (passive) scan of the web app | | weekly | never (artifact) |
| Dependabot | weekly update PRs: pip, the npm ecosystem (`web/`, pnpm lockfile), GitHub Actions, docker-compose images; patch + minor grouped per ecosystem, each major in its own PR; a version update waits 7 days after the release (`cooldown`), security updates never wait | | | |

Notes:

- **docker-compose** is read by neither trivy `config` nor checkov (both report "no supported
  files" for `infra/` today). semgrep's `p/docker-compose` checks it instead. trivy `config` and
  checkov stay on `infra/` for when a Dockerfile, Kubernetes manifest or Terraform arrives.
- **Scanners never share the platform's environment.** semgrep pulls packages with their own
  advisories (for example `mcp`); pip-audit and trivy must see only what the platform installs.
  So pre-commit runs semgrep and bandit in its own environments, CI runs pip-audit in its own
  venv, and `security.ps1` uses `.security\tools`. None of them is in `pyproject.toml`.
- **`tests/` is not scanned by semgrep** (`.semgrepignore`, and `exclude:` in the hook):
  fixtures hold fake JWT secrets and unsigned tokens on purpose. gitleaks still scans tests
  for real secrets. A custom `.semgrepignore` replaces semgrep's defaults, so they are listed
  in it.
- **Everything new is pinned:** the semgrep and bandit hooks by commit SHA (`rev: <sha>  #
  frozen: <version>`), GitHub Actions by commit SHA, Docker images by digest (a tag can be moved: Trivy's own GitHub Actions were hijacked this way in
  March 2026). Dependabot bumps the actions and the compose images; the scanner images in
  `security.yml`, `security-weekly.yml` and `security.ps1` are bumped by hand, together.

## Public repository

The repository is public (owner decision, 2026-12-12: free GitHub Actions minutes). Anyone can
read everything that is or ever was committed, and anyone can open a pull request from a fork.
Vulnerabilities are reported privately: [`SECURITY.md`](../SECURITY.md) (GitHub private
vulnerability reporting), never in a public issue.

**What is public.** The code, `docs/`, every review round in `reviews/`, PR descriptions and
comments, commit messages, CI logs and the artifacts a workflow uploads, and the whole git
history (deleting a file later does not unpublish it). So:

- never commit customer data: branch names and addresses of a real chain, real license,
  Commercial Register or Civil Defense numbers, certificate scans, people's names, emails or
  phone numbers. Tests, samples, demo data and screenshots use invented values
  (`@deraah.test`, the demo seed);
- never commit a secret, also not in a review file, a doc example, a log pasted into a PR or a
  test fixture (gitleaks runs in the pre-commit hook and on the full history in CI; a leaked
  secret is rotated, not just removed);
- a review round or a PR comment that describes an unfixed vulnerability is a public
  disclosure: report it through `SECURITY.md` instead and reference the advisory.

**What a fork's pull request can reach.** GitHub settings (owner): workflows of fork PRs need
approval for every outside contributor; private vulnerability reporting is on; the `main`
ruleset `protect-main` requires the Backend, Review gate, Secrets scan, Web, Security - code
and Security - infra checks. The workflows keep these rules (`tests/test_public_repo_workflows.py`
fails when one is broken):

- PR workflows use `pull_request`, never `pull_request_target`: a fork's run gets a read-only
  token and no secret. It runs the fork's own copy of the workflow and of
  `scripts/review_gate.py`, so a green check on a fork's PR proves nothing by itself: the
  owner approves the run, reads the diff (workflow and script changes included) and merges by
  hand;
- no expression (`${{ ... }}`) inside a `run:` script: PR titles, bodies and branch names
  reach a script only as environment variables;
- comment commands (`/review` ...) only from `OWNER`, `MEMBER` or `COLLABORATOR`;
- the one workflow with a write token outside a PR run (`dependabot-gate.yml`, `statuses:
  write`) runs the default branch's code, skips runs whose head repository is a fork, and its
  script posts a status only for a PR that the API says was opened by `dependabot[bot]` from
  a branch of this repository.

| Workflow | Trigger | Token permissions | Secrets | Can a fork reach it? |
| --- | --- | --- | --- | --- |
| `ci.yml` (CI) | `pull_request`, `push` to `main` | `contents: read`; Review gate job: + `pull-requests: write` (owner-approval notice) | none | Yes, after approval: runs the fork's code with a read-only token (GitHub downgrades the write permission for forks), no secret. The Dependabot shortcut is refused for a fork. |
| `security.yml` (Security) | `pull_request`, `push` to `main` | `contents: read` | none | Yes, after approval: read-only token, no secret; scanners run from pinned images. |
| `dependency-vetting.yml` | `pull_request` (also `edited`) | `contents: read` | none | Yes, after approval: read-only; runs the base branch's copy of the script (the PR's own copy only when the base has none: the PR that adds it); the PR body goes through `env`. |
| `pr-agent.yml` (PR Agent) | `pull_request`; `issue_comment` | `contents: read`, `issues: write`, `pull-requests: write` | `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `GROQ_API_KEY` (+ the job token); the job "AI review fallback" has no secret and a read-only token | Automatic run: no, skipped for a fork PR. Comment command: only when the owner, a member or a collaborator types it; it then runs from the default branch with the secret and reads the fork's diff through the API (never checks out or runs it). The diff is untrusted text for the model: the token can only comment. |
| `dependabot-gate.yml` | `workflow_run` (CI, Security completed) | `contents: read`, `pull-requests: read`, `checks: read`, `statuses: write` | none (job token) | No: the job is skipped unless the run's head repository is this repository and the branch is `dependabot/*`; the script then asks the API for the PR's author and head repository. Default-branch code only. |
| `security-weekly.yml` | `schedule`, `workflow_dispatch` | `contents: read` | `SCAN_USER_PASSWORD` | No: never runs on a PR; manual runs need write access. In a fork it would run without the secret and stop at its first step. |

A new workflow gets a row here and must pass the same test.

**CI cost.** CI and Security run once per PR (`concurrency` on `github.ref`, a new push cancels
the older run). The two heavy jobs, "Backend - integration" and "Infra", run only when the
PR's paths need them (`scripts/ci_paths.py`, the base branch's copy, job "Changed paths": docs, reviews, `web/` and
other workflows need neither; backend code needs integration only; `infra/`, `scripts/`,
`pyproject.toml`, `ci.yml` and any unknown path need both; if the "Changed paths" job itself
fails, both run). A job that is not needed reports "skipped", which the Dependabot gate counts as passed. The checks the ruleset requires are
never filtered.

## Dependabot

- **Grouping:** patch and minor updates of an ecosystem come in one PR; a semver-major
  update always comes in a PR of its own, so it is reviewed and reverted on its own.
- **Ignored majors** (`.github/dependabot.yml`): `postgres` (needs a data migration), `redis`
  (Redis 8 is AGPL: a licence decision), `langfuse/*` and `clickhouse/*` (observability
  stack), `typescript` and `@types/node` (must match the Node version `web/` runs on). These
  are upgraded by a decision and a plan, not by Dependabot (`docs/DECISIONS.md` 2026-12-09).
  Their patch and minor updates still come.
- **Review gate:** a PR opened by `dependabot[bot]` from a branch of this repository (never a
  fork: `pr_refusal` in `scripts/dependabot_gate.py`, from GitHub's own PR data) whose commits
  are all its own and that only modifies dependency lines needs no `reviews/<branch>.md`. Allowed: version strings in
  `package.json` (no `npm:` alias, git, `file:` or URL), requirement strings in
  `pyproject.toml`, `image:` lines in docker-compose files, `uses:` lines in
  `.github/workflows`, and the lockfile `web/pnpm-lock.yaml` under the guarantees below
  (against lockfile injection: a tarball from another host, git or `file:`, a link, another
  package under a known name, a missing or sha1 hash). No added, deleted or renamed file. Anything
  else falls back to the normal gate, which refuses it without an independent review.
- **Lockfile rules: pnpm only.** `web/` uses pnpm (since #73, 2026-12-13); its lockfile is
  `web/pnpm-lock.yaml`, checked by `scripts/pnpm_gate.py` (read by `scripts/pnpm_lock.py`
  without a YAML library). Installs are `pnpm install --frozen-lockfile`, the audit is
  `pnpm audit`. The `package-lock.json` rules (`scripts/npm_lock.py`) and the `npm audit`
  parser were removed on 2026-12-13: nothing checks an npm lockfile any more, so **a
  `package-lock.json` is refused by name, never accepted silently**: the Dependabot gate
  answers "an npm lockfile is not accepted" for one at any path and with any change (the PR
  then needs an independent review), the "New dependencies are vetted" check fails while
  one is in the PR's tree, and `tests/test_dependency_gate.py` fails if one is tracked. The
  guarantees for the pnpm lockfile:

  | Guarantee | `pnpm-lock.yaml` (lockfileVersion 9) |
  |---|---|
  | Dependency-only change | modified files only; `package.json` version strings of existing keys; and in the lockfile: `settings`, `overrides`, `patchedDependencies`, `catalogs`, the pnpmfile/extension checksums and the set of direct dependencies do not change |
  | Registry only | every `packages` key is `<name>@<semver>` (no named registry, URL, git, `file:`, runtime or crate key) and its `resolution` holds an `integrity` and nothing else (no `tarball`, `repo`, `directory`). A v9 lockfile has no URL for a registry package (pnpm builds it from the configured registry), so `.npmrc` and `pnpm-workspace.yaml` beside the lockfile and at the repo root may only name `https://registry.npmjs.org/`; a Dependabot PR cannot change those files |
  | No git / tarball / file / link | refused in `packages`, and in `importers` and `snapshots`: every reference must be a `packages` entry; specifiers are plain version ranges |
  | Aliases | a direct alias only if the base had the same one; a transitive alias must point at a registry `packages` entry |
  | Integrity | a full `sha512-` hash on every entry, and the hash of a `<name>@<version>` the base already had cannot change |
  | Lifecycle scripts | the lockfile does not record them (v9 has no `requiresBuild`). pnpm 10+ runs a dependency's build script only for packages the project allows (`pnpm.onlyBuiltDependencies` / `allowBuilds`), so the gate requires `packageManager: pnpm@10` or later in `package.json`, refuses `dangerouslyAllowAllBuilds`, and a Dependabot PR cannot edit the allow list (not a version line; `pnpm-workspace.yaml` is not a dependency file). A new package with a build script is therefore not run |
  | Versions match what Dependabot says | every changed direct version must be the `to` version of a `Bumps [name] from A to B` / ``Updates `name` from A to B`` line of the PR's commit messages (the PR title's versions for a single update). Transitive versions are not announced by Dependabot and are covered by the registry and integrity rules |

  Not covered: a version going down, and what a newly allowed version
  of an already allowed build package does. An unreadable lockfile or settings file is
  refused (the PR then needs an independent review).
- **Two steps, no waiting job.** The CI "Review gate" job checks the rules above in seconds
  (`dependabot_gate.py eligible`). `.github/workflows/dependabot-gate.yml` runs on
  `workflow_run` each time CI or Security completes on a `dependabot/*` branch and sets the
  commit status **"Dependabot gate (CI + Security green)"** on the PR head: pending while a
  check runs, failure if one is red or the PR is not dependency-only, success when all are
  green. **Merge only when that status is green.** Both steps run the default branch's copy
  of the script (CI reads it from the base commit; `workflow_run` always runs the default
  branch's files), so a PR cannot loosen its own rules, and the PR's code is only read by
  git, never run, next to the write token. Why not a job that waits: it bills runner minutes
  for the whole wait (up to an hour per push; decided when the repository was private, with
  2000 minutes a month, and still the cheaper design);
  `check_suite` never fires for suites created by GitHub Actions. lockfile-lint (MIT) was
  not added: the same checks are ~20 lines of the script, with no new npm package in the
  gate. The first Dependabot PR after merge confirms the `statuses: write` token on
  `workflow_run`.
- **What the rules cannot see.** In `package.json` only the version of a key that is
  already there may change (a new, dropped or renamed dependency is refused), but the value
  of any existing key passes, `version` and `engines` included. Commit authorship
  (`dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>`) is free text in
  git: it only catches a person's push to the branch; the real check is the PR as GitHub
  reports it (`pr_refusal`): author login `dependabot[bot]` of type `Bot`, and a head
  repository equal to this one (a fork can name its branch `dependabot/*`). The `status` entry
  point reads it from the REST API, `eligible` from the workflow's event payload. The "Review
  gate" check is green on an eligible PR even while the Dependabot status is pending or red:
  that status is the merge criterion for a Dependabot PR. CI and Security have no workflow
  path filters, so both always run; the integration and infra jobs may report "skipped"
  (`scripts/ci_paths.py`), which counts as passed, so the status cannot stay pending for a
  missing check.
- **The owner reads the diff and merges by hand.** There is no auto-merge. Look at what the
  gate cannot judge: a version going *down* (Dependabot's grouping can pick an older
  release than the one pinned), a `uses:` moving to another owner, a new registry in the
  lock file.
- A re-run check updates the status when its workflow completes. A Dependabot PR opened
  before the gate existed on `main` needs `@dependabot recreate` (its CI event carries the
  old base commit, which has no gate).

## semgrep rules are not pinned

`p/python`, `p/typescript`, `p/owasp-top-ten`, `p/docker-compose` and `p/github-actions` are
registry rulesets: semgrep downloads their current content on every run, and the registry
offers no versions. A rule added this week can flag code that has not changed.

**A PR that fails only because a new rule flags old code is not fixed in that PR.** The old
finding gets its own PR (fix it, or mark it as a false positive with the reason), and the
first PR waits for it or is rebased on it. Two reasons: the review of each PR stays about its
own change, and a security fix gets its own review.

In CI this case is rare: on a PR semgrep blocks only the findings the change **adds** (baseline:
the merge base with `main`; on `main`: the previous head). The whole-repo scan is a report. The
pre-commit hook, however, scans whole staged files, so editing an old file can surface an old
finding: handle it the same way. One exception on `main`: a push whose previous head is
unknown (the first push, or a force-push) has no baseline, so every ERROR in the repo blocks
that run until the old findings are fixed or marked.

`scripts/security.ps1` follows the same rules, and checks each tool's exit code: a tool that
crashed fails the run and its error output is shown (`.security\<tool>.err`). Its semgrep step
needs a clean tree (commit or stash first), because the baseline pass checks out the baseline
commit inside the working tree.

## Running the checks

```powershell
powershell -File scripts/security.ps1                     # everything CI runs (Docker needed)
powershell -File scripts/security.ps1 -Only semgrep,deps  # some of it
pre-commit run --all-files                                # the hooks on every file
```

`security.ps1` writes every report to `.security\` (git-ignored) and exits 1 when something
blocks. A full run takes a few minutes the first time (images and the trivy database), then
less (`.security\trivy-cache`). The pre-commit hooks need network on the first commit (to
install) and semgrep needs it on every commit (rules from the registry).

**Offline:** a commit without network fails at the semgrep hook. Commit when you are back
online; never `--no-verify` (AGENTS.md). If the registry itself is down for long, tell the
owner, who decides.

## Reading the results

- **pre-commit:** the hook prints each finding with file, line, rule and a link
  (`sg.run/...` for semgrep, `bandit.readthedocs.io` for bandit).
- **CI:** open the PR's "Security" workflow run. Each job's **summary** has one table per
  tool: severity, `file:line` (or package), rule or advisory id, detail; blocking findings
  first. A red job means at least one High/Critical finding (or a tool that did not run: a
  missing report never counts as a pass). The full JSON reports are the run's **artifacts**.
- **Weekly:** "Security (weekly)" run, artifacts `schemathesis` (JUnit report and output) and
  `zap` (`zap.html`). Triage them into issues or `fix/backend-*` PRs.

Severity in the tables: semgrep ERROR/WARNING/INFO; trivy and pnpm audit CRITICAL/HIGH/MEDIUM/LOW;
`UNRATED` where the tool has none offline (pip-audit, checkov). For a dependency, the detail
shows the fixed version: bump it (or wait for Dependabot's PR).

## Marking a false positive

Mark it on the flagged line, with the rule and the reason. A marker without a reason is
rejected in review, and every new marker is listed in the PR description (AGENTS.md).

```python
# nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text - `table` comes from the constant SCOPED_TABLES, the value is a bind
op.execute(sa.text(f"UPDATE {table} SET tenant_id = :t").bindparams(t=DEFAULT))
env = Environment(autoescape=False)  # nosec B701 - text/plain part only; the HTML part autoescapes
```

```ts
el.innerHTML = trusted; // nosemgrep: insecure-document-method - static string from i18n
```

- Never disable a rule for the whole repo, lower a severity, remove a hook, or add `|| true`
  to a gate to get a change through (AGENTS.md).
- A vulnerable dependency with no fix yet: write it in the PR under "Remaining review
  findings" with the advisory id and why it is not reachable; trivy and pnpm audit keep reporting
  it until the version is bumped.
- Generated or third-party paths that should never be scanned go in `.semgrepignore`
  (currently: `.venv/`, `web/node_modules/`, `web/.next/`, `openapi.json`, `web/src/types/api.d.ts`).

## The weekly scan

`.github/workflows/security-weekly.yml` (Sundays 03:00 UTC, or "Run workflow" by hand):

1. starts the stack (`infra.ps1 up`), loads the demo (`demo-seed --yes`) and the API;
2. logs in as the demo admin in the runner's own Keycloak with the password from the secret
   **`SCAN_USER_PASSWORD`** (Settings > Secrets and variables > Actions; any strong value:
   it becomes `KC_DEMO_PASSWORD` of that throwaway stack). The token is masked in the log and
   the artifacts are checked not to contain it;
3. schemathesis sends generated requests to every operation of `openapi.json` (20 examples
   each, within the token's 15 minutes);
4. builds and starts `web/` and runs ZAP's baseline (passive) scan against it.

schemathesis masks the `Authorization` header in its output (`--output-sanitize true`); a step
then redacts any remaining copy of the token, and refuses to upload if one is left.

It never runs on PRs and never blocks one.

**Locally:** `powershell -File scripts/security.ps1 -Only schemathesis` (needs `infra.ps1 up`
and Docker; about 5 minutes) runs the same image and options against an API started on its
own SQLite file (`.security/schemathesis/scan.db`, rebuilt with the demo) on port 8765, so
your database is never touched. That API gets no LLM or Langfuse keys and runs the offline
extractor (`LLM_PROVIDER=fake`, `APP_ENV=test`): every upload gets the same valid extraction,
so `POST /licenses/upload` is really exercised and fuzzed uploads never leave the machine. The token and the demo password are redacted from the output; the
failures per check are in `.security/schemathesis/summary.md`.

### Property-based API tests in pytest (`tests/test_api_fuzz.py`)

The same idea without infrastructure: Schemathesis (the Python package, dev extra) reads the
committed `openapi.json` and calls the FastAPI app **in-process** (a `TestClient`, without
the app's lifespan) on an in-memory SQLite. No network, no Keycloak (conftest's
`FakeVerifier`), files in memory, the offline extractor, rate limits off (they have their
own tests). Two tenants are seeded with the fake demo data. Callers: `admin`,
`licensing_manager`, a `regional_manager` scoped to one region, and a batch robot client
token for `/rpa/batch/*`.

Checks:
- every generated request: no 5xx; the status, content type and body match the schema; no
  stack trace, server file path or SQL in the answer;
- every operation that is not in the public list (`tests/authz_routes.py`) answers 401
  without a token;
- tenant B's case, task, asset, branch, user and grant ids asked by tenant A's admin: 404.

```powershell
pytest tests/test_api_fuzz.py              # quick subset (part of plain `pytest` and CI): admin, fixed seed, 3 examples per operation, about 1.5 min
pytest -m slow tests/test_api_fuzz.py      # full run: every role, 25 examples per operation, about 7 min
pytest -m slow tests/test_api_fuzz.py -k regional_manager   # one role
```

`slow` tests are left out of plain `pytest` (`pyproject.toml` `addopts`). A test that hangs
(longer than 60 s) stops the run with every thread's traceback (`faulthandler`), so CI never
waits on it. The live event stream (`/cases/{case_id}/events/stream`) is not fuzzed: it never
ends by design; its 401 and 404 are checked by the deterministic tests. False positives are
written next to the rule they concern in the test file (for example a 422 echoing the
caller's own input).

**Expected scan results: none.** Any ST101 (server error), ST103 (undocumented status) or
ST108 (response schema) is a bug. A missing LLM configuration is never a per-request 5xx:
with `APP_ENV=production` the API refuses to start without a usable provider
(`app/llm_startup.py`), and scans, CI and local runs use the offline `LLM_PROVIDER=fake`
(`app/extractor_fake.py`), which is itself refused outside development, local and test.
Only a real provider outage (down, 5xx, timeout) answers an upload with the documented
502/503 (`app.extractor.classify_error`).
