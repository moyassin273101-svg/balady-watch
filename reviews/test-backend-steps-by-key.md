# Review: test/backend-steps-by-key

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...9e94ecc53d70 on 2026-12-20 11:23._

### Verdict
`approve with nits`

### Findings
1. **[nit]** tests/steps.py:13 — rule §1.1: `FINISHED = ("done", "skipped", "cancelled")` re-states the complement of `OPEN_TASK_STATES` (`app/models/cases.py`) as a second copy in a new helper. `open_task()` and `advance_to()` now decide "open" from this copy; if the state partition ever changes (the model comment says that needs a migration), the helpers would silently disagree with the `uq_tasks_open_step` index the tests around them rely on. Fix: `from app.models import OPEN_TASK_STATES` and write `t.state not in OPEN_TASK_STATES` (or `_is_open`), so the helpers follow the schema's definition.
2. **[nit]** tests/test_cases.py:184 — rule §7.1: replacing the explicit keyword-only parameters (`assignee_id`, `assigned_hours_ago`, `due_in_hours`, `check_result`) with `**kw: object` erases the typed signature the old `_advance` had; `**_advance(..., due_in_hour=-1)` would now only fail at runtime, and callers no longer see which options exist. Fix: keep the keyword-only parameters on `_advance` and forward them, or drop `_advance` and call `advance_to(session, case, key, state, now=NOW, ...)` at the four call sites.
3. **[nit]** tests/test_cases.py:221-222 — rule §1.1: `open_steps` is misleading — it holds the `step_id` of *every* task on the case, finished ones included, not the open ones. Behaviour is right (it picks a step with no task at all), but the name contradicts the model's "open task" vocabulary and the `uq_tasks_open_step` comment. Fix: rename to `used_steps`/`task_steps`, or filter with `OPEN_TASK_STATES` if the intent really is open steps.
4. **[nit]** tests/test_engine.py:73 (and :88 nearby) — rule §8: the hunks convert `case.tasks[0]` to `task_at(case, "check_requirements")` / `task_keys(case)`, but the same two touched tests still identify the new task as `case.tasks[-1]`. The change's stated invariant ("never by position") is not kept in the functions it edits. Fix: `task = task_at(case, "complete_documents")` at :73 and `task = task_at(case, "submit_renewal")` at :88.

### Notes
- `task_at` returns the *latest* task on a step key while most replacements read `case.tasks[0]` (the earliest). Every current call site has exactly one task on that step (checked: demo seed, api_world fixtures, `_docs_task`, `submit_run`), so no assertion changes meaning today; a future test on a revisited step will get the newest task, which the docstring states explicitly.
- The helper module is not named `test_*`, so pytest does not collect it and the file-size hook counts it under the 500-line test limit (63 lines); `test_steps_helpers.py` gives the new helpers their own tests.
- `advance_to` keeps the old `_advance` semantics (finish open tasks, one new task, `case.state = "waiting_human"`, commits, refreshes the case); `test_steps_helpers` asserts identity after the refresh, so the session identity-map assumption is pinned.
- All changed files stay under the 500-line test limit (largest: `tests/test_cases.py`, 444); imports are unused-free and ordered, so ruff/pre-commit should pass.
- Tests-only change under `tests/`; no API contract, migration, tenancy or security surface is touched, so no `openapi.json`/`web/` regeneration or feature handoff applies (N/A by rule §10.1 "refactor/tooling").
