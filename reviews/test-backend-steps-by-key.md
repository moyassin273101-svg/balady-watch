# Review: test/backend-steps-by-key

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...aa44e6d80022 on 2026-12-20 11:27._

### Verdict
`approve with nits`

### Findings
1. **[nit]** tests/test_engine.py:88 — rule §1.2: the added `assert task_keys(case)[-1] == "submit_renewal"` is an order assertion in a test that is not about step order (the helper module's own docstring reserves `task_keys()` for order tests), and it duplicates the next line: `task_at(case, "submit_renewal")` already fails loudly if the new task is not on that step. Its failure message (`task_keys(case)`) also does not say what actually went wrong. Fix: drop line 88 and keep `task = task_at(case, "submit_renewal")`, or move the "newest task is on submit_renewal" check to a test that is about ordering.
2. **[nit]** tests/steps.py:41 — rule §1.2: `open_task()` fails with `task_keys(case)` alone, which neither shows how many tasks are open nor which ones, so a failure on a case whose steps are visited twice prints a list where nothing distinguishes the open task from the finished ones. `task_at` and `step_of` already put their key in the message; `open_task` is the odd one out. Fix: `assert len(tasks) == 1, [(t.step.key, t.state) for t in case.tasks]`.

### Notes
- Round-1 nits are all resolved in aa44e6d: the helpers now derive "open" from `OPEN_TASK_STATES` (the complement of the old `("done", "skipped", "cancelled")` is exactly that tuple), `_advance` keeps its typed keyword-only parameters and forwards them, `used_steps` is renamed, and both `case.tasks[-1]` sites in `test_engine.py` are gone. No `keys()` call remains in `test_engine.py` after the helper removal.
- Every replacement site was checked against the live code: `open_task()` is only used on freshly opened cases (exactly one pending task from `case_opening.open_case`), and every `task_at(case, key)` targets a step that has exactly one task today — demo seed `RYD-001` (steps recorded on the `submit_renewal` task, seeded on v3), `api_world`, `_docs_task`, `submit_run`, `test_steps_helpers` on the v3 template. No assertion changes meaning.
- `test_steps_helpers.py` does not use the `renewal_v2` fixture on purpose: `keys[0] == "submit_renewal"`, `pay_sadad` and `close_case` exist on the current v3 template; `advance_to` closes the first task (`pending`) via `OPEN_TASK_STATES` and the refreshed identity-map object is pinned by `task_at(...) is task is open_task(case)`.
- Imports are used and isort-ordered in every touched file (no F401); file sizes are within limits (largest touched test: `tests/test_cases.py`, 448 < 500; `tests/steps.py` 61 lines), and `tests/steps.py` is not collected by pytest.
- Tests-only change under `tests/`: no API contract, migration, tenancy or security surface is touched, so no `openapi.json`/`web/` regeneration or feature handoff applies; this is AI round 2 of 3 on the branch, and the round-1 file is committed and consistent with the diff.
