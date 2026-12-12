# Review: fix/backend-public-repo-hardening

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...500eeb120a81 on 2026-12-12 23:29._

### Verdict
`approve with nits`

### Findings

1. **[minor]** `.github/workflows/ci.yml:41` — rule 3.0 (AGENTS.md "Security checks": a gate is never weakened to get a change through) — the "Changed paths" job decides whether `Backend - integration` and `Infra` run by executing **the PR's own** `scripts/ci_paths.py` (the checkout is the merge commit). Every other gate input in this repo deliberately runs the *base* branch's copy ("Runs the BASE branch's `dependabot_gate.py`, never the PR's copy, so a PR cannot loosen its own rules"; same for `dependency_gate.py`). A PR can therefore report `backend=false`/`infra=false` for itself and have both heavy jobs skipped (reported as "skipped", which `dependabot_gate.PASSED` counts as passed). It cannot bypass the *required* ruleset checks, and it could already drop the jobs by editing `ci.yml`, so this is bounded — but it is inconsistent with the convention and not visible as a `ci.yml` edit. Fix: read the base branch's copy for the classification (`git show "$BASE_SHA:scripts/ci_paths.py"`), which fails open (unknown path ⇒ both jobs) exactly as documented, or state in the job comment why the PR's copy is acceptable here.

2. **[minor]** `tests/test_public_repo_workflows.py:10` — rule 3.0 (AGENTS.md rule 11: vet dependencies before adding them) — `import yaml` (PyYAML) is not declared anywhere: it is not in `pyproject.toml` (neither `dependencies` nor `dev`), and this codebase deliberately avoids it (`scripts/pnpm_lock.py` says "The gate runs on a bare Python in CI (no PyYAML)" and ships a hand-written reader). The test only works because `pre-commit` happens to pull PyYAML into `.[dev]`; if that changes, the module fails at collection and the whole Backend job goes red. Fix: add `pyyaml` to `[project.optional-dependencies] dev` (and record it in the PR's dependency section), or read the few needed keys without PyYAML / `pytest.importorskip("yaml")`.

3. **[nit]** `AGENTS.md:147` — rule 1.1 (the change does what the PR claims; docs match the code) — "PR-Agent … adds `/describe`, `/review`, `/improve` on every PR push" is no longer true: `.github/workflows/pr-agent.yml` now skips the automatic run for fork PRs, and `docs/SECURITY.md` documents that. Fix: qualify the sentence ("on every push to a PR from this repository; a fork's PR only through a comment command from the owner/collaborators").

4. **[nit]** `scripts/dependabot_gate.py:16-17` — rule 1.2 (a failure surfaces with a clear message) — the `eligible` entry point now requires `GITHUB_EVENT_PATH` + `GITHUB_REPOSITORY` and returns exit 3 with "no pull request data from GitHub" when they are absent, but the module docstring still presents it as a plain CLI (`dependabot_gate.py eligible <base> <head>`). Running it by hand to debug a Dependabot PR now silently reports "not eligible". Fix: note in the docstring that `eligible` runs inside the `pull_request` workflow (event payload) and that a manual run needs both variables.

### Notes

- The `pr_refusal` design is sound: `user.type == "Bot"`, case-insensitive head-repo comparison and the `head.sha` pin close the forged-commit and fork-branch `dependabot/*` holes, and both call sites (event payload for `eligible`, REST API for `status`) are covered by tests, including the "refuse before judging the diff" case.
- `Test the ci_paths table` is consistent: `web/`, `docs/`, `reviews/`, `.github/` (except `ci.yml`), `*.md` and empty ⇒ correct; unknowns go to both jobs (safe side). `alembic/`, `tests/`, `samples/`, `dashboard/` backend-only is right — the infra smoke script (`scripts/smoke_infra.py`) reads neither `openapi.json` nor `app/`, and `infra/docker-compose.yml` has no `web` service, so skipping it for `web/` changes is correct.
- `scripts/npm_lock.py` is a straight move (no rule changes) and the new fail-closed path (`npm_lock` missing ⇒ refusal) is tested; `pnpm_gate.py`/`pnpm_lock.py` are unaffected.
- Root `SECURITY.md` is new and not listed in the ownership table in `AGENTS.md` ("repo config (…)"). Backend/repo config is clearly the right owner, but adding it to that list keeps the table complete.
- I cannot see the PR body here: make sure the "MCP verification" section records N/A with a reason (no UI, no list/query change, so no Playwright/DevTools/k6 run) and that the new `tests/test_public_repo_workflows.py` dependency story (PyYAML) is mentioned under "New dependency" if you keep it.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...8ef166be4318 on 2026-12-12 23:38._

### Verdict
approve with nits

### Findings
1. **[minor]** `.github/workflows/ci.yml:21` (and `:173`, `:210`) — rule 1.1: the comment/`docs/SECURITY.md` promise "Fails open: a push to main, an unknown path or any error here runs everything", but only errors *inside the step* fail open. If the `changes` **job** fails (checkout/runner error), `integration`/`infra` are **skipped** because `if: needs.changes.outputs.backend != 'false'` is implicitly ANDed with `success()`; empty outputs then evaluate to "run", but the failed dependency skips them anyway. The heavy jobs are then reported "skipped", which `PASSED` in `dependabot_gate.py` counts as passed. The gate only goes red because the `changes` check itself is red, so nothing is silently green — but the stated guarantee is not what the code does. Fix: add `always()`/`!cancelled()` and gate on `needs.backend.result == 'success'` so a `changes` failure really runs the heavy jobs, or word the comment/docs to match (a failed `changes` job is a hard red, not a fail-open).

2. **[minor]** `scripts/dependabot_gate.py:118` — rule 1.2: `lock_problems` now catches only `(ImportError, SyntaxError)` (was `except Exception`). A lockfile module that fails to load for any other reason propagates; in the `eligible` entry point `main()` wraps it, but the `status` entry point (`main` → `post_status`, `:268-269`) has no `try`, so the `dependabot-gate` step crashes and no status is posted. Fix: keep a broad `except Exception` for the module load, or wrap `post_status` so a crash posts a `failure` status rather than leaving the previous one.

3. **[nit]** `tests/test_public_repo_workflows.py:36-40` — rule 8.1: `_jobs` calls `.group(1)` on `re.search(...)` with no `None` check, and the whole guard is a hand-rolled, indentation-sensitive parser. A workflow that grows a job without a `name:` (or reindents a field) makes the test die with `AttributeError` instead of a readable failure, which weakens the very guard that protects the public-repo rules. Fix: `match = re.search(...); assert match, block[:40]; return match.group(1)`, or parse with `yaml` if it ever becomes a dev dependency.

4. **[nit]** `CLAUDE.md:300` — "Workflows: `pull_request` only (never `pull_request_target`)" is inaccurate: the repo also uses `workflow_run` (`dependabot-gate.yml`), `schedule`/`workflow_dispatch` (`security-weekly.yml`) and `issue_comment` (`pr-agent.yml`). Fix: say "PR workflows use `pull_request`, never `pull_request_target`" so the rule matches the tree the new test enforces.

### Notes
- `pr_refusal`'s `head.sha == head` check is equivalent to the old `p["head"]["sha"] == head` filter in `post_status`, so it relies (as before) on `workflow_run.head_sha` being the PR head commit, not the merge commit — no regression, but worth confirming with the first real Dependabot PR.
- The "skipped counts as passed" path is now load-bearing for almost every Dependabot PR (`web/`, `.github/` changes skip both heavy jobs); it depends on GitHub creating `skipped` check runs for job-level `if` skips. The fixture already models this, but it is untested against a live run.
- A fork PR still executes its own `pull_request` `ci.yml`/`scripts/review_gate.py` (read-only token, no secret), so the "Review gate" check can be self-produced by a modified script. Not introduced here (the PR's own `review_gate.py` was already run), and the owner's manual merge review is the backstop; the "Public repository" section could state this explicitly.
- On the PR that adds `scripts/ci_paths.py`, `HEAD^1:scripts/ci_paths.py` is absent, so both heavy jobs run — intended fallback, correct for this change.
- No endpoint/query/large-table change, so k6 is N/A; MCP verification (§9.1) is not assessable from the diff alone (PR body not included).
