# Review: feat/backend-demo-e2e

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...345b0f86e6a8 on 2026-12-08 19:16._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/demo.py:`_refuse` — rule safety (destructive dev-only command): the guard only looks at `companies.name`, but `reset_schema` then drops every table, including `users`, `audit_log` and other tenants' rows. A database with users or audit rows but no company, or one that uses the demo company name, is wiped with no further check. `audit_log` is meant to be append-only. Fix: also refuse when `users`, `audit_log` or `cases` hold rows that are not the demo's (or any other tenant's rows). Alternatively, require an explicit `--yes` and print the database URL host and name before dropping.

2. **[minor]** app/services/demo_driver.py:`drive`/`run_live`/`act` — rule 3.production: the module docstring says it is "Never in production", but only `demo.py` and the CLI check `is_production()`. `act()` auto-approves finance approvals and uploads evidence, so any other caller, such as a future endpoint or a worker hook, could do the same. Fix: call `is_production()` at the top of `drive()` and `run_live()` and raise `DemoError`.

3. **[minor]** app/services/demo_driver.py:`drive` (`session.get(Task, nxt.task_id)`) — tenant rule: `Session.get` is not filtered by `tenant_id`. Fix: query with `Task.tenant_id == tid`, or use `engine.current_task`.

4. **[minor]** orchestrator/mock.py:`_output` — CLAUDE.md "functions that depend on today take an optional `today`": `date.today()` is called directly. Tests such as `test_demo_driver` and `test_demo_e2e` compare against `date.today()` and could flake across midnight. Fix: pass an optional `today`, or compute it from the run's clock.

5. **[minor]** scripts/infra.ps1 / infra/postgres/langfuse-db.sh — the script creates the role only when it is missing and never runs `ALTER ROLE ... PASSWORD`. If `.env` is regenerated while the Postgres volume survives, `LANGFUSE_DB_PASSWORD` no longer matches and Langfuse fails to log in. The existing `dbSecrets` guard in `Initialize-EnvFile` covers only the three older DB secrets. Fix: add `ALTER ROLE langfuse PASSWORD :'pw'` in the else branch, or add `LANGFUSE_DB_PASSWORD` to the guard.

6. **[nit]** tests/test_demo_driver.py (last test) — `assert datetime.utcnow()` is always true and tests nothing, and the `Branch ... == 20` assertion has nothing to do with the test's name. The `datetime` import exists only for that line. Fix: remove both.

7. **[nit]** app/services/demo_driver.py (before `case_of_branch`) — there are three blank lines, which linters flag as E303. Fix: use two.

8. **[nit]** agents/renewal/scripted.py:`_plan`/`_conclude` — `facts["step"]` raises `KeyError` if the runner's prompt shape changes. This is a hidden coupling to the runner's JSON prompt. Fix: add a test that asserts the shape the scripted model parses, so that a runner change fails loudly.

### Notes
- Checked `app/services/assignment.py`. Role order is honored (`[default_role, *REVIEW_ROLES]` tries the officer role first), so the new licensing-manager fallback does not outrank a branch officer.
- `sla_ratio` moved from `tasks.py` to `sla.py`. A grep found no remaining importers of the old location. The `openapi.json` change and `docs/API_CONTRACT_P2.md` are updated together.
- The mock robot's `ok` scenario now returns paid, issued and a Gregorian expiry. Check that no existing tests or the contract test still expect `paid=false` or `1449-01-01`. The contract doc was updated.
- I did not verify the Langfuse, ClickHouse and Redis image tags or the headless-init variable names against upstream. A first `infra.ps1 up -Observability` run on a clean machine should confirm them.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...391570f49282 on 2026-12-08 19:23._

### Verdict
approve

### Findings
None.

### Notes
- Clean factorization of `cli_demo.py` and `app/services/demo_driver.py` keeps `cli.py` and `engine.py` well within the 300-line limit.
- Guarding `demo-seed` and `demo-run` with both `is_production()` and the foreign-data check (`_foreign_data`) ensures local demo resets cannot inadvertently destroy real tenant data.
- Exposing `sla_stage` (0–3) in `MyTaskOut` (`api/schemas_live.py`) cleanly satisfies frontend issue #33 without leaking SLA threshold calculation logic to the client.
