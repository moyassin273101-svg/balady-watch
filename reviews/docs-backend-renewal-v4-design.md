# Review: docs/backend-renewal-v4-design

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a17cc8073f85 on 2026-12-20 14:46._

### Verdict
`changes requested`

### Findings

1. **[major]** docs/features/renewal-v4-design.md:122 — rule §1.1: `attempt` counts claims and "at the 3rd claim without a result the task goes to the licensing manager", but this is applied to both batch actions, while §i.8 sends the reply robot through `masar_read_reply/work` daily with no "no reply yet" result in the contract. For step 2 (`masar_clearance_reply`) an unanswered request is the normal state for days: the robot claims the task every daily run, so the 3rd daily claim (calendar days — possibly 2 business days across a weekend) hands the step to a person, contradicting §e (lines 191–195: stage 1 ticket after 3 business days, stage 2 escalation after 5, "The task stays open for the robot; it does not move") and the whole point of waiting for the evictions officer. Fix: state that for `masar_read_reply` a claim that finds no inbox answer is not a failed attempt (return an explicit per-item result such as `no_reply` that is acknowledged without incrementing failures), and limit the 3-failure/3-claim hand-off to failed results or to `masar_open_request`; the wait is governed only by `wait_stages`.

2. **[major]** docs/features/renewal-v4-design.md:56 — rule §1.1 / §2.1: the rollout switch ("v4 becomes the active Balady renewal template only for tenants that have a Masar account set up … A tenant without it keeps opening v3") cannot work with the current template registry as described. `app/portals/registry.py` resolves one definition per template kind (`template_def(kind)`), `app/services/case_triggers.py:86` resolves the trigger row's `template_key` to that single definition, and `app/services/templates.py:38-40` deactivates the active version whenever a new one is written for a tenant. Once the adapter's `balady_renewal` is v4, every tenant that opens a case calls `ensure_template(v4)` and loses v3 — including the demo tenant and tests the design says stay on v3 — and "One template, not two" leaves no v3 definition to select. Fix: specify the per-tenant selection mechanism (e.g. keep both `TemplateDef`s in the adapter and resolve v3/v4 per tenant — `portal_accounts.key = masar_main` — where the trigger link resolves the definition, with a test that a tenant without `masar_main` still opens v3), and align the "one template, not two" bullet with it.

3. **[minor]** docs/features/renewal-v4-design.md:232 — rule §3.1 (rule 1): the body limit (≤ 256 KB) contradicts the accepted payload (≤ 100 items, each with `reply_text` ≤ 2000 chars, line 137). 100 × 2000 Arabic characters × 2 bytes UTF-8 ≈ 400 KB before JSON overhead, so a valid maximum-size results call would be rejected by the body limit the robot was told is legal. Fix: choose consistent limits (e.g. body ≤ 1 MB, or lower `items`/`reply_text`) and state the worst-case request size the robot may send.

4. **[minor]** docs/features/renewal-v4-design.md:90 — rule §6 / §1.1: the write path for `tasks.outcome` on `closure_decision` is not specified. That step is an existing `approval` (`POST /tasks/{id}/decide`, `app/services/human_tasks.py:107-142`, which takes `approve`/`reject`); the design only says the API adds `outcome` to the task and case views, never how `transfer`/`cancel` is sent or what `reject` means on a step with outcomes (today a reject hands the task to the licensing manager — the same assignee). Similarly, line 71's "a missing or unknown outcome → the task goes to the licensing manager as a hand-off" acts on a task that is already `done`, and `hand_to_human` only works on open tasks; on step 3 it would hand the task back to the same licensing manager. Fix: state the request field/endpoint that carries the outcome (and the 422 when a step with `StepDef.outcomes` is completed without one), what `reject` does there, and how a `done` task without an outcome is re-opened (same row, escalated) without breaking `uq_tasks_open_step`.

5. **[minor]** docs/features/renewal-v4-design.md:256 — rule §4.1: the PR plan omits schema changes it needs. PR 4 adds the `case_settings` table (and `wait_stages` if stored on `template_steps`) but lists no migration and the migrations only go to 0025 (PR 3). PR 3 writes `robot_runs`/`robot_definitions` rows with `mode = batch` and actions `masar_open_request`/`masar_read_reply` (§c line 157), but the existing CHECK constraints in `app/models/robots.py:30-43,74-76,94-97` allow only `attended|unattended` and the Balady actions, and migration 0025 does not mention widening them. A second portal account (`masar_main`) also needs a `PortalAdapter` change: `PortalAdapter` holds a single `AccountSpec`. Fix: add migration 0026 for PR 4, add the check-constraint widening (and its downgrade) to PR 3, and name the adapter change for the Masar account and its robots.

6. **[minor]** docs/features/renewal-v4-design.md:137 — rule §3.1 (rule 1): `replied_at: "…"` has no format or validation while every other result field does (pattern, enum, max length). The inbox is an Arabic government portal, and this repo already handles Hijri/garbled dates on the Balady side (`docs/features/renewal-submit-first.md` §4). Fix: pin the accepted format (Gregorian ISO 8601 UTC with offset) and the verdict for a Hijri or unreadable date (reject as `invalid` with Arabic `detail`, or accept with a note), as with `new_expiry_date`.

7. **[nit]** docs/features/renewal-v4-design.md:181 — rule §1.1: a reply for a number whose case is no longer active returns `already_recorded`, although nothing is stored; the contract (line 141) defines `already_recorded` as "same item, same values: idempotent repeat", so the robot's log reads as recorded while the officer's closure answer is silently dropped. Fix: use a distinct verdict (or an `unknown`-style answer with audit `masar.reply_refused`), or record the answer on `masar_requests` with a note so a closure answer is never lost without a trace.

### Notes

- The index entry satisfies `tests/test_instruction_files.py::test_the_feature_handoff_is_wired_into_the_pr_and_the_review` (`(renewal-v4-design.md)` in `docs/features/README.md`); no instruction-file or file-size rule is affected by this docs PR.
- `docs/DECISIONS.md` has no 2026-12-20 line for the Masar/v4 decision; add it when the owner approves (with the open questions of §i recorded).
- This file sits in `docs/features/` but is not in the 8-section `TEMPLATE.md` shape; PR 1 (`feat/backend-step-outcomes`) must convert it into the feature handoff (purpose, roles, endpoints, data, screens, tests, security notes) per skill `feature-handoff`.
- The "no duplicate Masar request" heading overstates the guarantee: if a robot is still alive past the 4 h lease when a second run claims the item, the `attempt > 1` search only finds requests already created, so two requests can still be opened. Worth listing under "Known limits" with the manual follow-up in Masar.
- Docs-only PR: per `AGENTS.md` "Review gate" it needs a non-Claude round (non-Claude reviewer down → owner round), and the design is marked "for the owner's approval", so record that round before merge.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...6008d6e1431f on 2026-12-20 14:52._

### Verdict
`changes requested`

### Findings
1. **[major]** docs/features/renewal-v4-design.md:62 — rule §1.1 / §2.1: the rollout plan ("keeps both definitions in the Balady adapter", §h PR3's `extra_accounts`) cannot work with the adapter/registry code as it stands. `app/portals/base.py:84-86` rejects repeated template kinds ("template kinds repeat"), `app/portals/registry.py:56-70` `_check` rejects the same `kind` twice in one adapter (`template 'balady_renewal' is also used by 'balady'`) on first discovery (all adapters fail with `AdapterError`), `templates()`/`template_def(kind)` (93-99) and `ensure_templates` assume one definition per kind, `PortalAdapter.problems()` (base.py:102-113) validates every `RobotSpec.step_key` only against `self.template.steps` (so v4 Masar robots fail on a v3 `template`, and v3 robots fail on a v4 one), `RobotSpec` (base.py:25-32) has no `account_key`, and `base.py:10-13` keeps its own `ROBOT_ACTIONS` copy that PR3's widening of `app/models/robots.py`'s CHECK constraints does not touch. Fix: name the multi-version/multi-account adapter shape in the design and PR plan: e.g. `template_versions` beside `template`, `account_key` on `RobotSpec`, `_check`/`problems` keyed by (kind, version) and checking robots against all versions/accounts, `templates()`/`template_def`/`templates_for`/`robot_steps()` made version/account-aware, and both `ROBOT_ACTIONS` lists widened together.

2. **[major]** docs/features/renewal-v4-design.md:63 — rule §1.1: `renewal_template_for` decides v4 by "the tenant has the portal account `masar_main`", but `ensure_robot_setup` (`app/services/robot_registry.py:156-187`) creates every adapter account for every tenant and is called by `seed_base` (`app/services/seed.py:137`) and `set_robot_operator`. Once PR3 puts `masar_main` in the adapter, the next `make seed` or CLI setup on the demo tenant (which line 69 says "stays on v3") creates the row and silently switches it to v4 — exactly the "wrong tenants switched to v4" risk PR4 lists. Fix: state that `masar_main` is created only by an explicit admin/owner action (not by `ensure_robot_setup`/`seed_base`), or make the switch an explicit opt-in column/flag (e.g. on `portal_accounts` or `case_settings`) that the resolver reads; add a test that seeding/setup alone does not switch a tenant to v4.

3. **[minor]** docs/features/renewal-v4-design.md:90 — rule §1.1: "In `step_case`, when the current task is `done`" cannot happen as written: `engine.current_task()` (`app/services/engine.py:77-80`) returns only open tasks (`OPEN_TASK_STATES`), and `_step` (228-235) goes straight to `next_step()` when there is no open task. Literally implemented, a `done` step 2/3 never triggers the branch, and `next_step()` opens step 3 for a `no_closure` answer or step 4 for `"end"`. Fix: state that the branch is evaluated in `_step` when there is no open task, over the most recent `done` task of the highest step that has a task (before `next_step()`), idempotently (existing `skipped` rows mean already branched).

4. **[minor]** docs/features/renewal-v4-design.md:168 — rule §1.1: the `masar_read_reply` item is keyed by `masar_request_no` and has no `work_id`, but §g (lines 274-275) requires `work_id` to be "a task of this tenant, of this action's step, claimed by this `claim_id` (else `invalid`)". As written the claim/lease binding is either impossible for every reply item or absent, letting the reply robot report without ever calling `/work`. Fix: either keep `work_id` on reply items or state that for `masar_read_reply` the `claim_id` check resolves `request_no` → its step-2 task (`batch_claim_id == claim_id`, else `invalid`).

5. **[minor]** docs/features/renewal-v4-design.md:190 — rule §1.1: "Every result writes a `robot_runs` row ... work as for attended runs" hides different semantics. Attended `robots.finish_run` (`app/services/robots.py:338-356`) also runs `after_finish` and, for a `done` own-step run, `awaits_check` moves the task to `checking`, starting the LLM agent check (`agent_checks.py:20-24`); batch results are supposed to complete the task themselves (step 2 with outcome). Also the step-1 `done` write path (inserting `masar_requests`, marking step 1 `done`, timeline/audit) is never stated, and `request_run` (`robots.py:207-243`) never refuses a `mode=batch` definition. Fix: say batch results write the `robot_runs` row directly (no `awaits_check`/agent check; name `robot_definition_id`, `portal_account_id`, `requested_by`), that a `done` step-1 result stores `masar_requests` and completes the task in the item transaction, and that the run button/refuses batch definitions.

6. **[minor]** docs/features/renewal-v4-design.md:112 — rule §6.1: the plan regenerates only `openapi.json` (PR1 line 292, PR3 line 294); an API change must also regenerate `web/src/types/api.d.ts` and `web/src/schemas/generated/*.gen.ts` (`gen:api`, `gen:zod`) in the same PR. "The web shows them in its own PR" only covers screens. Fix: add the generated web outputs to PR1/PR3/PR4 in §h.

7. **[nit]** docs/features/renewal-v4-design.md:53 — rule §1.1: "Only cases opened after the v4 deploy use v4" and "The kind has two live versions" (line 56) contradict the per-tenant switch that follows: a tenant without `masar_main` keeps opening v3 after the deploy, and per tenant only one version is active. Fix: reword to "cases opened after the tenant is switched to v4" and "two versions, one active per tenant".

8. **[nit]** docs/features/renewal-v4-design.md:133 — rule §1.1: `GET .../work` claims items and (for `masar_open_request`) counts `attempt` toward the 3-claim escalation; a client timeout/retry or a second GET in the same day burns attempts without the robot doing anything wrong (e.g. three restarts inside a 4 h lease). Fix: state that a repeated work call is idempotent (same `claim_id`, no new attempt) or count `attempt` only on a first lease per day / on failed results; consider making the claim a POST.

### Notes
- §b.1 extends `ensure_template`'s field comparison only with `next_by_outcome`; `StepDef.outcomes` (PR1) and `wait_stages` (PR4) are also written to `template_steps` and must join `_step_fields`/`expected` (`app/services/templates.py:15-17,29-30`), otherwise a stored row mismatches or a change goes undetected.
- `masar_requests` `UNIQUE (tenant_id, case_id)` leaves no way to record a second Masar request if the first is closed/rejected in Masar; add it to Known limits or allow a new row per reopened request.
- `ensure_robot_setup` currently writes every `RobotSpec` on `spec.key` (the adapter's single account) with mode `attended`; PR3 should say it uses the robot's own `account_key` and `batch` mode, and does not seed Masar robots for tenants without the account.
- `robot_definitions.definitions_by_step`/`robot_steps()` and `case_triggers.compatible_robots` filter on `adapter.account.key`; they need the extra-account lookup or v4 Masar steps show the wrong account / get no definitions.
- Round 1 findings 1–7 are addressed in the text; the items above are what remains (plus the round-1 notes on the DECISIONS row and the later 8-section handoff).

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...c41a2ff62510 on 2026-12-20 14:57._

### Verdict
approve with nits

### Findings
1. **[nit]** docs/features/renewal-v4-design.md:188 — rule 1.1: Minor schema ambiguity in `no_reply` payload specification. Line 188 states that a `no_reply` item is `{"masar_request_no": "…", "status": "no_reply"}` (keyed by request number without `work_id`), whereas lines 193–195 state that "Reply items carry the `work_id` they were claimed with, like step-1 items: the platform checks `work_id` belongs to this tenant, to step 2, to this `claim_id`... otherwise `invalid`". Fix: Clarify whether `no_reply` items must also include `work_id` (recommended, as the robot received `work_id` when claiming work via `/work`) or specify that the platform resolves `work_id` from `masar_request_no` for `no_reply` results within the active claim.

### Notes
- The phased PR implementation roadmap in §h is cleanly decoupled and minimizes regression risks on v2/v3 cases.
- The derived display state approach in §f («بانتظار إفادة الإخلاء») avoids unnecessary schema churn or state desynchronization.
- Explicit opt-in per tenant via `case_settings.balady_renewal_version` safeguards unmigrated tenants effectively.
