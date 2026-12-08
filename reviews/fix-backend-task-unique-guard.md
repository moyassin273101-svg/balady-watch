# Review: fix/backend-task-unique-guard

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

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

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...5d3d749c69b1 on 2026-12-08 12:05._

### Verdict
approve with nits

### Findings
1. **[minor]** alembic/versions/0012_task_open_step_guard.py:36 — rule: migrations / data safety. The cleanup keeps the lowest-id open task, not the most advanced one. If the older row is `pending` and the newer one is `submitted` or `checking`, the migration cancels the one with progress. Cancelled tasks can also still have an active `robot_runs` row (`ACTIVE_RUN_STATUSES`). Fix: prefer the furthest-progressed open task, or at least state in the docstring that the oldest is kept regardless of progress and that active runs of cancelled tasks are left as they are. Duplicates are not expected, so a documented limit is enough.

2. **[minor]** app/services/engine.py:158 — `step_case` retries `_step` once. If the second attempt also hits `uq_tasks_open_step`, it raises a raw `IntegrityError` to the Temporal activity. Fix: add a comment that this is intended and left to the activity retry, and make sure `workflows/` treats it as retryable and not as a non-retryable failure.

3. **[nit]** tests/test_task_guard.py:42 — `test_step_case_goes_on_from_the_task_another_attempt_started` simulates the race by faking stale reads. The retry path is only exercised on SQLite's error text. The Postgres branch (`diag.constraint_name`) has no test. Fix: add an `integration`-marked test, or at least a unit test that builds an error whose `orig.diag.constraint_name` is set.

4. **[nit]** app/services/engine.py:171 — `_is_open_step_conflict` matches the SQLite message text exactly. This breaks silently if the table gains another unique constraint on the same columns. Acceptable for now. Fix: no change needed.

### Notes
- Checked: every other `Task(...)` creation and state change in `app/` either creates a different step's task (seed, `cases.py`) or moves an existing open row to another open state. The new index should not trip them.
- `docs/DECISIONS.md` and the CLAUDE.md migration list are updated. No API change, so `openapi.json` is not affected.
- The frozen `OPEN_TASK_STATES` copy in the migration is guarded by a test and a comment in the model.
