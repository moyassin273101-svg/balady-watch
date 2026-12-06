# Review: feat/backend-case-model

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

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
