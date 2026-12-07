# Review: feat/backend-case-model

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...9cd008729a6d on 2026-12-07 02:53._

### Verdict
approve with nits

### Findings
1. **[minor]** `api/main.py` (`/check`) and `cli.py` (`check`) — rule 1.3 / 2.2: `run_checks()` and `open_due_cases()` commit separately. If the second step fails, the alerts are already committed and no cases are opened. The same two-step sequence is copied into the API and the CLI. Fix: add one service entry point (for example in `app/services/checks.py`) that runs both and is called from both places.
2. **[minor]** `app/services/cases.py`, `open_due_cases` `except IntegrityError` block — rule 1.2: the check matches on `str(e.orig)`, which depends on the DB driver's message text. The `"UNIQUE constraint failed: cases."` clause also swallows any other unique violation on `cases`, not just `uq_cases_active_asset`. No test covers the `continue` branch. Fix: after the `IntegrityError`, re-query for a running case on that asset and `continue` only if one exists, otherwise re-raise. Add a test that simulates a parallel winner.
3. **[minor]** `tests/test_cases.py` (`api_world`, `test_check_opens_cases`, CORS test) — rule 8.5: these tests use the real `date.today()` instead of the pinned `TODAY`/`NOW` used elsewhere in the file. They can flip when the day or the 90-day window changes. Fix: pin the date, for example by seeding data relative to a fixed `today` passed through the service, or by freezing the clock.
4. **[minor]** `app/services/cases.py`, `get_case` — rule 1.1: a timeline step with no task row and `seq < reached` is shown as `skipped`. The templates have no `skip_if`, so this is a guess. A cancelled or out-of-order case could show steps as skipped that never ran. Fix: record skips explicitly (a `skipped` task row), or restrict and document the heuristic.
5. **[minor]** PR scope, `docs/DESIGN.md`, `docs/API_CONTRACT_P2.md`, `docs/DECISIONS.md`, `docs/rpa/BALADY_ROBOT_CONTRACT.md` (commit `95312fa`) — rule 2.4 / 7.5: P2.2 robot-design docs are bundled with the P2.1 code. The contract text names `robots:run` and `robots:read` permissions that are not in the `app/authz.py` POLICY. Fix: split the docs into their own PR, or say in the PR description that these permissions are intentionally not yet in POLICY.
6. **[nit]** `tests/test_cases.py` — rule 8: there is no direct POLICY test for `cases:read`, only API-level coverage. Fix: add a short parametrized test over roles.
7. **[nit]** `api/cases.py` — the 404 `detail` `"الحالة دي مش موجودة"` is in Egyptian dialect, while the rest of the user-facing Arabic is Modern Standard Arabic. Fix: use `"الحالة غير موجودة"`.
8. **[nit]** `cli.py` (`check`) — rule 7.3: the "renewal cases opened" summary line is in English. Fix: print it in Arabic, like the other end-user messages.
9. **[nit]** `app/services/cases.py` — `sla_ratio()` is defined but never used. Fix: remove it until a caller needs it.
10. **[nit]** `alembic/versions/0007_cases.py` — rule 4: there are no indexes on `cases.template_id`, `tasks.step_id` or `tasks.completed_by`. The non-null boolean and int columns have no `server_default`. Fix: add them in a follow-up migration if joins on these columns are expected.
11. **[nit]** `api/main.py` — `WEB_ORIGINS` is read at import time, so tests that change it must reload the module. Fix: read it in an app factory, or document the limitation.

### Notes
- Checked: `Principal.can_any` exists (`app/services/access.py:46`) and returns true if the user has any grant for the resource and action, so `/dashboard/summary` is correctly gated.
- Not verified: the `app/authz.py` POLICY lines were not in the diff context. I could not confirm that `assets:read` is granted to the roles the tests expect (`OFFICER`, `VIEWER`). If that is wrong, finding 6 becomes a major.
- New tables use `TenantScoped`, and the new queries filter by tenant and `branch_scope`. Out-of-scope ids return 404 rather than 403, so existence is not leaked.
- `TemplateMismatchError` is a `RuntimeError` raised from `ensure_templates()`. If it fires inside `/check`, the API returns a 500 with no Arabic `detail`. Consider catching it at the API layer.
- This PR changes permissions (`cases:read` in `app/authz.py`), so a Codex round is owed after 2026-12-22 (AGENTS.md table).

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...2903822a02c4 on 2026-12-07 02:58._

### Verdict
approve with nits

### Findings

1. **[minor]** `app/services/checks.py` (`run_daily`) — rule 1.2/1.3: `run_checks` and `open_due_cases` now share one transaction. If case opening raises (for example a template mismatch), the alerts and legacy renewal jobs roll back with it. A failure in the new case feature can then block the MVP's alerting. Fix: wrap case opening in a savepoint or a second transaction that runs after the alerts commit. If the shared fate is intentional, say so in a docstring and add a test that pins it.

2. **[minor]** `api/main.py` (`/check`) and `cli.py` (`check`) — rules 1.2 and 7.2: neither layer catches a failure from `run_daily`, such as a template mismatch. The user would get a raw 500 or a traceback instead of a message in Arabic. Fix: catch the expected exceptions and return an Arabic `detail`, or an Arabic CLI error.

3. **[minor]** `tests/test_cases.py` (`api_world`, `test_check_opens_cases`) — rule 8.5: these tests use `date.today()` instead of a pinned date, so they can drift as the clock moves. Fix: pin the date, or have the API under test read its "today" from an injectable source.

4. **[minor]** `app/services/assets.py` (`list_assets`) — rule 3.1: the `Region` outer join and the `Region.code == f.region` filter have no explicit `tenant_id` condition. `list_cases` already filters this way. Fix: add `Region.tenant_id == tid` to the join condition.

5. **[nit]** `api/main.py` (CORS middleware) — `allow_methods=["*"]` and `allow_headers=["*"]` are broader than the web client needs. Fix: list only the methods and headers it uses, and keep `X-Total-Count` in `expose_headers`.

### Notes
- `Principal.can_any` exists in `app/services/access.py:46`, so the diff's use of it resolves.
- The robot-callback token that passes through the browser (docs only in this PR) needs a security review in P2.2 against rule 3.3: hashed, one-time and bound to the case.
- `docs/API_CONTRACT_P2.md` includes P2.2 robot content that goes beyond P2.1 scope. It is harmless as documentation, but make sure it is labelled as planned.
- `/check` gains the field `cases_opened`. This is additive, and `openapi.json` is regenerated.
- Migration 0007 has a working `downgrade`, and `tests/test_migrations.py` is updated.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...a571b65ed846 on 2026-12-07 03:03._

### Verdict
approve with nits

### Findings
1. **[nit]** app/services/cases.py:144 — rule 3.1: `_overdue_clause` and the `assignee_id` subquery (line 192) query `Task` via `exists()` without filtering by `Task.tenant_id == tid`. Because `Case` is already tenant-scoped, no cross-tenant data can leak, but rule 3.1 requires filtering every query on a tenant-scoped table by tenant (and it allows PostgreSQL to use tenant indexes). Fix: pass `tid` into `_overdue_clause` and add `Task.tenant_id == tid` to both `exists()` clauses.
2. **[nit]** api/schemas.py:198 — rule 6.2: The description for `TaskOut.id` reads `"null for timeline steps not reached or skipped"`, but skipped steps create a task row in state `skipped` and retain their `id` (as specified in `docs/API_CONTRACT_P2.md` and verified in tests; only upcoming steps have `id = None`). Fix: change the field description to `"null for upcoming timeline steps not reached yet"`.

### Notes
- Round 1 and Round 2 fixes cleanly addressed transaction atomicity in `run_daily`, concurrency safety in `open_case` (nested transaction savepoints), and Arabic localization for `TemplateMismatchError`.
- Migration `0007_cases.py` correctly defines `downgrade()` and supports partial unique indexing across both PostgreSQL and SQLite.
- `openapi.json` is fully in sync with the new schema and routes (`/assets`, `/dashboard/summary`, `/cases`, `/cases/{id}`).
