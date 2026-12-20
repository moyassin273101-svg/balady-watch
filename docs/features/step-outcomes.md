# Step outcomes (branching in the case engine)

| | |
|---|---|
| Status | backend only; no registered template uses it yet (v4 comes in PR 4) |
| Last updated | 2026-12-20, `feat/backend-step-outcomes` (PR 1 of `renewal-v4-design.md` §h) |
| Owners | backend: Claude Code backend session · web: frontend session (PR 5) |
| Design | `docs/features/renewal-v4-design.md` §b and §j; `docs/DESIGN.md` §2 (the engine) |

## 1. Purpose and user story
Before this, the case engine was strictly linear: the next step was always the next `seq`.
Renewal v4 needs the answer of one step to choose the next one (the evictions officer's
answer: closure or no closure; the licensing manager's decision: transfer or cancel).

- As the licensing manager, I finish a step by choosing its outcome (with a note), so that
  the case goes down the right path without anyone skipping steps by hand.
- As anyone reading a case, I see which outcome was chosen, which steps were skipped
  because of it, and why the case closed.

Out of scope here: the v4 template, the Masar robots and the transfer's data change (§j.5):
PRs 3 and 4.

## 2. Roles
No new permission. Finishing a step uses the existing guard of "تم".

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| Assignee of a person's step (any `TASK_ROLES` role) | `tasks:complete` on the case's branch | the step's `outcomes` and the chosen `outcome` | finish their own task with an outcome and a note |
| `licensing_manager` | `tasks:complete`, `tasks:complete_escalated` | as above | finish an escalated or handed-off task with an outcome |
| Anyone with `cases:read` on the branch | `cases:read` | the case's `outcome`, each timeline step's `outcomes` / `outcome`, skipped steps | nothing new |

## 3. API endpoints

| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `POST /api/v1/tasks/{task_id}/complete` | `require("tasks", "complete")` + assignee / escalated rule | `TaskComplete` + optional `outcome` (`^[a-z_]+$`, ≤ 32) | `TaskOut` (+ `outcomes`, `outcome`) | additive field; also closes a handed-off task with an outcome |
| `GET /api/v1/cases/{case_id}` | `require("cases", "read")` + branch scope | — | `CaseDetail` (+ `outcome`; timeline `TaskOut` + `outcomes`, `outcome`) | additive fields |
| `GET /api/v1/cases` | as today | — | `CaseItem` (+ `outcome`) | additive field |

**Errors** (new ones; the others as before)

| Status | When | `detail` |
|---|---|---|
| 422 | the step has outcomes and none was sent | اختر نتيجة هذه الخطوة |
| 422 | the outcome is not one of the step's | هذه النتيجة غير متاحة لهذه الخطوة |
| 422 | an outcome was sent for a step without outcomes | هذه الخطوة لا تقبل نتيجة |
| 422 | an outcome without a note | اكتب السبب أو ملاحظة |
| 422 | the outcome does not match `^[a-z_]+$` or is longer than 32 | (Pydantic) |
| 403 / 404 | not the assignee / another branch or tenant | as before |

## 4. Data touched
Migration **0023** (`0023_step_outcomes`); its downgrade refuses while any new column
holds a value.

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `template_steps.outcomes`, `next_by_outcome` (JSON) | written by `ensure_template` from `StepDef`; NULL for every existing step | tenant | — |
| `tasks.outcome` | written on "تم" / hand-off close | tenant + branch (the task's case) | `task.complete` / `task.human_decision` with `after.outcome` |
| `tasks` (new `skipped` rows, note `branch:<outcome>`) | written by the engine | tenant | `task.skip` (reason `branch`, outcome, from/to step) |
| `cases.outcome` | written when an outcome's target is `end` | tenant | `case.close` with `after.outcome` |
| `agent_steps` | one timeline row per branch (`workflow` tool, decision `info`) | tenant | — |
| `alerts` | one critical alert when a branching step is done without a usable outcome | tenant | — |

`events.emit` (ids only) for every skipped task, as for other task changes.

**Engine rules** (`app/services/outcomes.py`, called by `engine._step` when no task is
open, before `next_step()`): the done task of the highest step that has a task; when its
step has `next_by_outcome`, the steps between it and the target get `skipped` tasks; target
`end` skips every step left, sets `cases.outcome`, and `close_case` then neither applies a
new expiry nor marks `expiry_missing`. Idempotent: once a later step has a task, nothing
happens. A done branching task without a usable outcome makes the case wait (logged, one
alert), never guess. `outcome_problems()` (`app/templates.py`), checked by every adapter,
allows only forward jumps, one target per outcome, and outcomes on `human`/`robot` steps.

## 5. UI screens and states
web: to be filled by the frontend session (PR 5): an outcome picker on "تم" when the task
has `outcomes`, the chosen outcome on the timeline, skipped steps greyed with the reason,
and the case's closing outcome.

## 6. Tests that prove it

| What | Test |
|---|---|
| Registered templates branch only forward; wrong branches refused | `test_step_outcomes.py::test_the_registered_templates_branch_only_forward`, `test_a_wrong_branch_is_refused` |
| Old templates store no outcomes | `test_old_templates_store_no_outcomes` |
| Skip to the target, audit, timeline, idempotent | `test_no_closure_skips_the_decision_and_goes_to_the_submission` |
| `end` closes without a renewal | `test_closure_opens_the_decision_then_the_decision_ends_the_case` |
| No usable outcome: wait and one alert | `test_a_finished_branching_step_without_an_outcome_waits_and_alerts_once` |
| Linear cases never branch | `test_a_linear_case_never_branches` |
| 422 rules, note required, stored and audited | `test_the_outcome_is_required_with_a_note_and_stored`, `test_a_step_without_outcomes_refuses_one`, `test_the_outcome_field_is_validated_by_shape` |
| Another user cannot finish it | `test_an_unrelated_user_cannot_finish_the_step` |
| Hand-off closed with an outcome | `test_a_handed_off_branching_step_is_closed_with_an_outcome` |
| Case view shows the outcome | `test_the_case_view_shows_the_outcome` |
| Migration downgrade refuses with data | `test_the_migration_downgrade_refuses_while_an_outcome_is_stored` |
| The existing engine tests (v2, v3) unchanged | `test_engine.py`, `test_renewal_submit_first.py`, … |

## 7. Security notes
- No new route and no new permission; the outcome rides on the existing guarded "تم"
  (`require` + assignee rule + branch scope: another branch or tenant gets 404).
- Input: closed list per step, pattern and length checked twice (Pydantic, service).
- Every branch is audited as the system's; the person's choice is audited under their name.

## 8. Known limits and follow-ups
- A case opens with its first task `pending` (`case_opening`). A template whose **first**
  step is a person's would leave it unassigned; v4's first step is a robot, so this is
  not changed here.
- An `approval` step cannot have outcomes (approve/reject has its own path).
- PR 4 adds the v4 template and the transfer (§j.5); PR 5 the screens.
