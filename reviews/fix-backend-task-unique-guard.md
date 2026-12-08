# Review: fix/backend-task-unique-guard

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...61470aae6ea0 on 2026-12-08 11:59._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/engine.py:155-163 — rule: transactions and idempotency. `step_case` catches every `IntegrityError` and retries once, not only a conflict on `uq_tasks_open_step`. An unrelated violation (FK, check constraint, a bug) is retried and then raised from the retry. That hides the first error and does the work twice. Fix: check that the error concerns `uq_tasks_open_step` before retrying, as `agent_checks.py:135` and `users.py:_is_duplicate_grant` do. Otherwise re-raise immediately.

2. **[minor]** alembic/versions/0012_task_open_step_guard.py:31-36 — rule: audit and events. The migration cancels duplicate open tasks with a raw `UPDATE`. It writes no `case_events` or `agent_steps` row, so the live panel will not show the change. It also overwrites any existing `note` on those tasks. A cancelled duplicate may still have a robot run in progress or a `check_claimed_at` claim. Fix: keep the existing note, for example by appending the text with `COALESCE(note || ' | ', '')`. Also clear `check_claimed_at`. State in the docstring and `DECISIONS.md` that no event is emitted, because duplicates are not expected.

3. **[nit]** alembic/versions/0012_task_open_step_guard.py:32-35 — the duplicate lookup joins `older` on `case_id` and `step_id` only, with no tenant condition. The index is also tenant-blind. This is safe only because `case_id` is globally unique. The existing cross-tenant test (`tests/test_cases.py`) inserts a task of another tenant that points at our case, and this PR had to move that test to `steps[1]` to avoid the new guard. Fix: add a comment saying that cross-tenant rows on one case are treated as duplicates. Alternatively, add a test showing that this is intended.

4. **[nit]** alembic/versions/0012_task_open_step_guard.py:23 — the frozen copy of `OPEN_TASK_STATES` can drift from `app/models/cases.py`. If someone adds a state to the model, `tests/test_migrations.py` may not notice the partial-index predicate change. Fix: add a small test that asserts the migration constant equals the model's `OPEN_TASK_STATES` at this revision, or add a comment in `cases.py` that changing the open states needs a new migration.

### Notes
- I checked the places that create `Task` rows (`cases.py:51`, `engine.py:86`, `seed.py`). None of them opens a second task for a step that already has an open one, so the guard should not break existing flows.
- `test_step_case_goes_on_from_the_task_another_attempt_started` does reach the conflict path, because its monkeypatches simulate the stale read. It does not test a real concurrent commit. A Postgres `integration` test would show the race for real.
- The partial unique index is declared in the model and in the migration, so `test_migrations` parity should hold on both SQLite and Postgres.
- `CLAUDE.md` and `DECISIONS.md` are updated. No API change was made, so no `openapi.json` regeneration is needed.
