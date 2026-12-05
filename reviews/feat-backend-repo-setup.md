# Review: feat/backend-repo-setup

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...075b7db on 2026-12-05 18:08._

### Verdict
`approve with nits`

### Findings
1. **[minor]** .github/workflows/ci.yml:31 — rule 6.1: the drift check compares `openapi.json` byte for byte with what `app.openapi()` outputs. That output depends on the installed FastAPI and Pydantic versions, and `pyproject.toml` only has a lower bound (`fastapi>=0.110`, Pydantic not pinned at all). A new FastAPI or Pydantic release can make CI fail, and `tests/test_openapi_export.py:42` fail locally, with no API change. Developers on different versions will also keep overwriting each other's `openapi.json`. Fix: pin FastAPI and Pydantic to a compatible range (e.g. `fastapi>=0.110,<0.116`), or add a constraints/lock file used by both CI and local setup, and note in CLAUDE.md that `export-openapi` must run on the pinned versions.
2. **[nit]** scripts/review.ps1:97 and :109 — rule 2.4 / AGENTS.md "Review process" step 3: the 3-round cap is counted per reviewer, so one branch can collect up to 6 rounds (3 claude + 3 codex). AGENTS.md says "At most two fix rounds" in total, with one Codex review owed afterwards. Fix: cap the total number of rounds at 3, and allow one extra round only when `-Reviewer codex` runs on a branch that claude has already reviewed. Or update AGENTS.md to say the cap is per reviewer.
3. **[nit]** scripts/review.ps1:73 — rule 1.2: when Codex fails, the log is searched for `quota` or `rate limit` anywhere in it. A different failure whose log contains one of those words (e.g. a quoted diff, or a network error mentioning a rate limit) would be treated as "out of quota" and quietly switch to the claude reviewer. Fix: match Codex's specific usage-limit error text, and print the last log lines when falling back so the reason can be seen.
4. **[nit]** .github/workflows/ci.yml:49 — rule 3.2 / 4.3: `DATABASE_URL` uses the `postgresql+psycopg` driver, but `psycopg` is not in `pyproject.toml`. It does nothing today because the alembic step is skipped and there are no integration tests yet. Once P1 adds them, the job will fail on import. Fix: add `psycopg[binary]` to the dependencies in the P1 PR (or now, under an `integration` extra), and document `DATABASE_URL` in `.env.example`.

### Notes
- The `export-openapi` CLI messages are in English. That's acceptable under rule 7.2 because the command is for developers and CI, not end users. Use Arabic if it ever becomes user-facing.
- `pytest -m integration -q || [ $? -eq 5 ]` is correct under the Actions bash shell (`$?` is pytest's exit code). Remove the exit-code-5 allowance once P1 adds real integration tests, so an empty test selection can't hide a misconfigured marker.
- `.githooks/pre-push` blocks `git push origin HEAD:main` and deleting `main`, which is the intent. It is only a local safeguard; turn on branch protection on GitHub as well.
- `docs/DESIGN.md` and `docs/archive/DESIGN_v1.md` are new in this diff, so the design has no earlier version on `main` to compare against. Check them as documents rather than against a design baseline.
- I did not run the review script itself (PowerShell and the `codex`/`claude` CLIs). Its fallback path (`limit` → claude) and the header saying a Codex review is still owed are untested. Test them once by hand before relying on them.

## Round 2

_Reviewer: claude (fallback: Codex usage limit) - main...5dac285 on 2026-12-05 18:10._

### Verdict
`approve with nits`

### Findings
1. **[nit]** .github/workflows/ci.yml:49 — rule 3.2 / 4.3: this is still open from round 1. `DATABASE_URL` uses the `postgresql+psycopg` driver, but `psycopg` is not a dependency in `pyproject.toml`, and `DATABASE_URL` is not documented in `.env.example`. Nothing breaks today because the alembic step is skipped and there are no integration tests yet. The job will fail on import once P1 adds them. Fix: add `psycopg[binary]` in the P1 PR (or now, under an extra), and document `DATABASE_URL` in `.env.example`.
2. **[nit]** scripts/review.ps1:94 — rule 2.4 / AGENTS.md "Temporary reviewer" (the claude reviewer must be "limited to read-only tools"): `Bash(git diff:*)` also allows `git diff --output=<file>`, and that option writes a file. The claude reviewer is therefore not strictly read-only. Fix: accept and document this, or tell the reviewer in `scripts/review_prompt.md` never to pass `--output`. Another option is a narrower pattern such as `Bash(git diff main...HEAD:*)`.
3. **[nit]** AGENTS.md:33 — rule 8.4: the local gate is plain `pytest`. Once P1 adds `@pytest.mark.integration` tests, that command will also try to reach Postgres/Temporal, and it will fail on a machine without `docker compose up`. CLAUDE.md says the unit-test gate is `pytest -m "not integration"`. Fix: make AGENTS.md (and the "How to test" section of the PR template) say `pytest -m "not integration"`. Or add `addopts = "-m 'not integration'"` to `[tool.pytest.ini_options]`, so plain `pytest` skips integration tests by default.
4. **[nit]** api/openapi_export.py:7 — rule 1.1: `DEFAULT_PATH` is relative to the current working directory. If `python cli.py export-openapi [--check]` is run from any folder other than the repo root, it writes or checks the wrong file. In `--check` mode it fails with "out of date" when the real problem is the folder. Fix: resolve the path from the module location: `Path(__file__).resolve().parents[1] / "openapi.json"`.

### Notes
- Round 1 findings 1–3 are fixed. FastAPI and Pydantic are pinned to the minor versions installed in `.venv` (0.165.1 / 2.14.4), and that comment is in `pyproject.toml`. The round cap now counts all rounds, with a separate allowance for owed Codex catch-up rounds. Fallback is triggered only by Codex's own message ("hit your usage limit"), and the script prints the log lines when it falls back.
- `Get-TotalRounds` is now defined (5dac285) before its first use, so the round-1 `Write-Error` path no longer throws "command not found".
- `test_committed_contract_is_up_to_date` imports `api.main`, which imports `app.models` and creates an SQLAlchemy engine for `sqlite:///balady_watch.db`. It does not connect, because `init_db()` only runs in the lifespan handler, so rule 8.2 holds. Keep it that way: never call `init_db()` or open a session when the module is imported.
- If a `-Reviewer codex` catch-up run on a branch with 3 claude rounds hits the usage limit, the claude fallback stops with "Round limit reached". That is correct, but the message doesn't say Codex was the one that failed. Consider saying so.
- I did not run `scripts/review.ps1` itself (that would mean starting nested reviewer processes). The header line saying a Codex review is still owed and the round numbering are checked only against the round-1 file committed on this branch.

## Round 3

_Reviewer: claude (fallback: Codex usage limit) - main...ecc8d4e on 2026-12-05 18:11._

This is the third review round, after rounds 1 and 2. Below are the open findings and two new ones in the docs and CI.

### Verdict
`approve with nits`

### Findings
1. **[minor]** docs/DESIGN.md:125 — rule 3.4 / AGENTS.md "Locked decisions" (amend `docs/DESIGN.md` where they differ): the architecture diagram still says `Keycloak (SSO/Roles)`. AGENTS.md locks Keycloak to identity only, with roles, `user_roles`, scope and assignment kept in the platform DB and enforced by Casbin. This PR adds both documents, so the approved design contradicts the rule written next to it. P1/P3 authors who follow DESIGN.md could put roles in Keycloak. Fix: change the label to `Keycloak (SSO/Identity)`. Add a sentence in §10 that roles and scope live in the DB (Casbin) and are managed from the platform UI.
2. **[minor]** docs/DESIGN.md:173-188 — rules 3.1 / 4.2: the §9 data model has no `tenant_id` on tenant-owned tables (`assets`, `cases`, `tasks`, …). It also doesn't mention the legacy `renewal_jobs` table or that `License` stays as an alias for `assets`. All three are locked decisions for P1 in AGENTS.md. Fix: add a note to §9 that every table carries `tenant_id` (single tenant `deraah`), `renewal_jobs` moves to a legacy table and is never deleted, and `License` remains an alias of `assets`.
3. **[nit]** .github/workflows/ci.yml:49 — rules 3.2 / 4.3 (open since round 1): `DATABASE_URL` uses the `postgresql+psycopg` driver, but `psycopg` is not in `pyproject.toml`. `DATABASE_URL` is also not documented in `.env.example`. Nothing breaks yet, but the job will fail on import once P1 adds migrations or integration tests. Fix: add `psycopg[binary]` (and `alembic`) in the P1 PR, or now under an extra, and document `DATABASE_URL` in `.env.example`.
4. **[nit]** .github/workflows/ci.yml:34-48 — rule 8.4: the job is named "integration: Postgres / Temporal", but only a Postgres service is defined. Temporal-marked tests will have no server to connect to in CI. Fix: in P1, add a Temporal service (e.g. `temporalio/auto-setup` or the dev server in a step), or use `temporalio.testing.WorkflowEnvironment.start_time_skipping()` in those tests. Until then, rename the job to match.
5. **[nit]** .github/workflows/ci.yml:8-10 — rule 1.1: `concurrency.cancel-in-progress: true` also applies to `push` on `main`. Two merges close together will cancel the first merge's CI run, so a `main` commit can end up with no completed check. Fix: `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`.

### Notes
- Round 2 findings 2–4 are fixed. `review_prompt.md` now forbids `--output`. `addopts = "-m 'not integration'"` makes plain `pytest` the unit-only gate. `DEFAULT_PATH` is resolved from the module. The round-limit message now says when Codex was the one that failed.
- `pytest -m integration` in CI correctly overrides the `addopts` marker, because the last `-m` wins. Once P1 adds real integration tests, remove the `|| [ $? -eq 5 ]` allowance.
- The web job uses `cache: npm` with `web/package-lock.json`. If Kimi adds `package.json` without a lockfile, `setup-node` and `npm ci` will fail. Tell Kimi to commit the lockfile from the start.
- `export-openapi` CLI output is in English. That's acceptable under rule 7.2, because the command is for developers and CI.
- I did not run `scripts/review.ps1`, CI, or `pytest`. I only read the diff and the files above.
