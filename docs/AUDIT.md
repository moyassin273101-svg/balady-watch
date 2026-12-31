# Audit log

Rule 10 of the security rules (AGENTS.md): every sensitive operation writes one row of
`audit_log` in the same transaction as the change. The table is append-only (database
triggers refuse UPDATE, DELETE and TRUNCATE; migration 0005). Code: `app/services/audit.py`.

## What a row says

| Column | Meaning |
|---|---|
| `actor`, `actor_user_id` | who: the user's email and id, or `cli`, `system` (engine, daily check, timeouts), `robot` (a robot callback, authenticated by the run's token), `agent` (the Renewal Agent) |
| `action`, `entity`, `entity_id` | what: `task.approve` on `task` 12 |
| `before`, `after` | the values that changed, and the context (case, task, counts). Never a token, a password or a file's content |
| `tenant_id` | the tenant |
| `at` | when, UTC |
| `outcome` | `success`, `denied` (a refused attempt) or `failed` (the operation ran and ended in failure: a failed or timed-out robot run) |
| `request_id` | the `X-Request-ID` of the API call; in the worker, the request that woke the case workflow; empty for the CLI. The same id is on every log line of that request (docs/DECISIONS.md 2026-12-11) |

## Coverage

| Operation | Action | Actor | Written in | Test |
|---|---|---|---|---|
| Case opened | `case.open` | who ran the check (user, `cli`), else `system` | `case_opening.open_case` | `test_audit_coverage.py` |
| Case closed | `case.close` (+ `asset.renewed`) | `system` | `engine.close_case`, `renewal.apply_new_expiry` | `test_audit_coverage.py`, `test_renewal_close.py` |
| Case cancelled | `case.cancel` (reason `superseded`: a new license replaced the case's one and the user chose to cancel) | user | `supersede._end_case` | `test_asset_versions.py` |
| Daily check | `check.run` | user or `cli` | `checks.run_daily` | `test_audit_api.py` |
| Task done ("تم") | `task.complete` (`after.outcome` on a step with outcomes) | user | `human_tasks.complete_task` | `test_human_tasks_api.py`, `test_step_outcomes.py` |
| Branch taken by a step's outcome | `task.skip` (reason `branch`, outcome, from/to step) per skipped step; `case.close` with `after.outcome` when the outcome ends the case | `system` | `outcomes.apply_branch`, `engine.close_case` | `test_step_outcomes.py` |
| Hand-off closed by a person | `task.human_decision` | user | `handoff.close_handoff` | `test_agent_followups.py` |
| Approval | `task.approve`, `task.reject` | user | `human_tasks.decide` | `test_human_tasks_api.py`, `test_audit_api.py` |
| Nafath confirmed | `task.nafath_confirmed` | `system` | `nafath.on_robot_step` | `test_task_emails.py` |
| Email link used | `task_link.use` | user | `task_links.resolve` | `test_audit_api.py` |
| Robot run requested | `robot_run.start` | operator, or `agent` | `robots.request_run`, `agent_checks.request_agent_run` | `test_audit_coverage.py` |
| Launch block issued to the operator's browser (a refused second launch changes nothing and is not audited) | `robot_run.launch` | operator | `robots.launch` | `test_audit_coverage.py` |
| Robot run cancelled | `robot_run.cancel` | user | `robots.cancel` | `test_audit_coverage.py` |
| Robot result (done, failed, contract mismatch) | `robot_run.result` | `robot` | `robot_results.record_result` | `test_audit_coverage.py` |
| Tab closed, start or callback timeout | `robot_run.abandon`, `robot_run.timeout` | `system` | `robots.abandon`, `robots.sweep` | `test_audit_coverage.py` |
| Document uploaded | `document.upload` | user, or `robot` | `documents.upload`, `robots.record_file` | `test_human_tasks_api.py`, `test_audit_coverage.py` |
| Document download links issued | `document.links` (document ids, never a URL) | user | `asset_documents.list_with_links` | `test_asset_versions.py` |
| Certificate uploaded for review | `license_draft.create` | user | `intake.extract_draft` | `test_license_intake.py` |
| License archived by a newer one | `asset.supersede`, and for its running case `case.close` / `case.cancel` / `case.transfer` (reason `superseded`) | user | `supersede.supersede` | `test_asset_versions.py` |
| License suspended / cancelled / active again | `asset.status` | user | `asset_status.set_status` | `test_asset_versions.py` |
| License created | `asset.create` | user, `cli` | `intake.confirm_draft`, `licenses.create_from_extraction`, `importer` | `test_audit_coverage.py`, `test_license_intake.py` |
| License edited | `asset.update` (expiry before/after) | user, `cli` | `importer` (the only edit today) | `test_audit_coverage.py` |
| Excel import | `asset.import` (summary) + `branch.create`, `asset.create`, `asset.supersede` per row (never `asset.update`: an expiry is not changed in place) | `cli` | `import_cli.import_excel` | `test_audit_coverage.py` |
| Excel import through the API | `asset.import_preview` (counts, nothing written), then on commit `asset.import` (counts) + `branch.create`, `asset.create`, `asset.supersede` per row | user | `import_plan.preview`, `import_plan.commit` | `test_import_api.py` |
| License intake cleanup | `license_intake.cleanup` per tenant and run: counts only (`failed` when a file could not be deleted) | `cli` / system | `intake_cleanup.cleanup` | `test_intake_hardening.py` |
| Users and roles | `user.create`, `user.link`, `user.first_login`, `user_role.grant`, `user_role.revoke` | admin, `cli`, `system` | `users` | `test_users_access.py`, `test_auth_api.py` |
| Branches, master sheet | `branch.create`, `branch.update` (before/after), `master_sheet.preview`, `master_sheet.import` (counts), with `asset.create` / `asset.supersede` per license | user | `branches`, `branch_import`, `master_import` | `test_branches.py`, `test_master_import.py` |
| Robot registry | `robot_definition.create`, `robot_definition.update` | admin | `robot_registry` | `test_robot_registry.py` |
| Masar branch name confirmed | `branch.masar_name` (`after.task_id`) | the licensing manager | `masar_branch` | `test_masar_setup.py` |
| Masar batch (robot client results) | `masar.request_opened`, `masar.request_failed` (failed), `masar.request_conflict` (denied), `masar.result_refused` (denied), `branch.masar_name`, `masar.reply`, `masar.reply_conflict` (denied), `masar.reply_late`, `masar.reply_refused` (denied) | the robot client (`robot_client:<key>`) | `masar_results`, `masar_replies` | `test_masar_batch.py`, `test_masar_replies.py` |
| Balady violations snapshot (robot client) | `violation.snapshot` per stored or changed violation (`after.run_key`, `after.verdict`; no item data), in the item's transaction | the robot client (`robot_client:<key>`) | `violation_snapshot` | `test_violations_snapshot.py` |
| Case about a violation (pay the fine, object) | `case.open` (`after.trigger`, `after.violation_id`, `after.repeat_count`); its tasks as any case; `case.transfer` when a new license replaces the old one | the user who pressed the button | `violation_cases.open_case`, `supersede` | `test_violation_cases.py` |
| Robot console reserves a ready run | `robot_run.reserve` (success, or `denied` with `after.code` NOT_ALLOWED); the start is the existing `robot_run.start` on the first callback; a reservation not started in time `robot_run.release` (failed, START_LOST) | the console's device user; the system for the release | `robot_console` | `test_robot_console.py` |
| Robot console local harness (development only): the device user's role; one ready run made from the CLI | `user.create`, `user_role.grant`; `robot_run.console_test` (`after.process`, `after.provider_switched`) beside the run's own `robot_run.start`; `robot_definition.update` (provider) with `--switch-provider` | `cli`; the account's robot operator for `robot_run.start` | `console_harness` | `test_console_harness.py` |
| Masar reply entered by hand / closure decision | `masar.reply` (`after.manual`), `masar.reply_conflict` (denied), `case.closure_decision`, `asset.transfer` (before/after `branch_id`), `asset.status` (cancel) | the licensing manager | `masar_manual`, `closure_decision` | `test_masar_closure.py` |
| Renewal v5 stages: a Balady submission recorded by hand; a finished stage found without proof; the archive record | `case.portal_submission` (before/after `portal_request_no`, `task_id`, `document_id`), `task.proof_missing` (`after.stage`, `after.missing`), `case.archive` (ids only) | the licensing manager; the engine (`system`) | `portal_submission`, `stage_gate` | `test_renewal_v5_proof.py`, `test_renewal_v5_stages.py` |
| Renewal v5: a step that waits for the robot's reading given back to the robot; a license download closed by hand with its new expiry date | `task.proof_recheck` (before: state, assignee, `check_result`; `after.missing`, `after.robot_run_id`) with the run's own `robot_run.start` by the same person, `task.human_decision` (`after.new_expiry_date`); `case.archive` is also written when a person closes the handed-off `close_case` step (same transaction, once per case) | the licensing manager or the task's assignee | `proof_recheck`, `handoff`, `stage_gate` | `test_renewal_v5_followups.py` |
| Renewal version switched (v3 ↔ v4) | `case_settings.renewal_version` (a 409 refusal: `failed`) | the admin, or `cli` | `renewal_version` | `test_renewal_switch.py` |
| Robot clients (batch robot tokens) | `robot_client.create`, `robot_client.rotate`, `robot_client.revoke`; `robot_client.refused` (outcome `denied`: revoked, expired or action not held) | admin, CLI; the robot client | `robot_clients` | `test_robot_clients.py` |
| Case triggers | `case_trigger.update` (before/after); a robot step nobody serves: `task.skip` | admin; system | `case_triggers.update`, `engine` | `test_case_triggers.py` |
| Portal account people | `portal_account.update` | admin, `cli` | `robots.set_account_people` | `test_robots.py` |
| Demo data | `seed.demo`, `demo.seed`, `demo.keycloak_users` | `cli` | `seed`, `demo`, `demo_keycloak` | `test_audit_coverage.py` |
| Refused attempt (403) | `access.denied`, outcome `denied` | user | `api/audit_denied.py` | `test_audit_api.py` |

`tests/test_audit_api.py::test_every_changing_route_is_audited_or_exempt_with_a_reason`
lists every POST/PUT/PATCH/DELETE route with its action: a new one fails the test until it
is audited (or listed as exempt with the reason). Two are exempt: the tab heartbeat and the
robot's step callback.

## Refused attempts

A 403 answered to a **signed-in user** writes `access.denied` under their name, with the
route template, its path values and the Arabic reason: both when the role does not allow
the operation and when the object is not theirs (a task assigned to someone else, an upload
on a case of a branch where they may not upload). A suspended account's calls are recorded
the same way.

Not written to `audit_log`, on purpose:

- **401** (no token, bad or expired token): there is no user to name. It is in the access
  log and counted by the failed sign-in limit.
- **404 for an object outside the caller's scope**: it is answered exactly like a missing
  object, and it cannot be told apart from a wrong id without giving that away in the data.
- **A refused robot or tab token**: no user; logged with the run id.
- **429**: in the access log.

A user's refusals are bounded by their rate limit (reads 300/min, writes 60/min), so the
table cannot be flooded through this.

## Agent decisions

The Renewal Agent's verdicts, hand-offs and the SLA escalations are in `agent_steps` (the
case's own timeline), not repeated in `audit_log`. What a person decides instead of the
agent is in both (`task.human_decision`). `agent_steps` is not append-only at the database
level: see "Open" below.

## Reading it

`GET /api/v1/admin/audit-log?limit=100&cursor=<id>` (global `audit:read`): newest first.
When older entries remain, the response header `X-Next-Cursor` carries the `cursor` of the
next page. Keyset paging on the row id: a page costs the same however deep it is.

## Open

- `agent_steps` has no append-only trigger (owner decision needed: add one, or copy the
  agent's verdicts to `audit_log`).
- The frozen Streamlit dashboard has no sign-in: a license it creates is recorded as
  `system`.
- No filters on the audit read yet (action, entity, actor, outcome, dates); add them with
  the admin screen that needs them, with an index on what it filters.
- Retention and export of `audit_log` are not decided.
