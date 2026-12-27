# Balady renewal v5: 12 stages with proof

| | |
|---|---|
| Status | backend only (web: plan in `web/docs/renewal-stages-ui-plan.md`) |
| Last updated | 2026-12-27, PR #164; follow-ups PR `fix/backend-renewal-v5-followups` |
| Owners | backend: backend session · web: frontend session |
| Design | [`renewal-stages-design.md`](renewal-stages-design.md) (owner answers 2026-12-23); `docs/rpa/OPERATOR_CONSOLE.md`; `web/docs/renewal-stages-ui-plan.md` |

## 1. Purpose and user story
A Balady renewal is shown and run as 12 fixed stages, each with a status and a proof, and
**no stage is done without its proof**.

- As a licensing manager, I see where every renewal stands (stage n of 12) and what proves
  each finished stage, so that nothing is closed on somebody's word.
- As an admin, I switch my tenant's new renewals to v5 when the robots are ready; the
  default stays v3 and v4 keeps working.

A stage is a view over template steps (`template_steps.stage`); the proof is read from data
the platform already stores (`app/services/stage_proof.py`), nothing is copied.

| No | Key | Step(s) (`BALADY_RENEWAL_V5`, `app/portals/adapters/balady.py`) | Proof kinds |
|---|---|---|---|
| 1 | `masar_request` | `masar_clearance_request` | `masar_request_no` |
| 2 | `masar_reply` | `masar_clearance_reply` | `masar_reply` |
| 3 | `submit` | `submit_renewal` | `portal_request_no`, `portal_screenshot` |
| 4 | `nafath` | `nafath_approval`, `nafath_verify` | `nafath_reading` (the robot's reading only) |
| 5 | `documents` | `request_documents` | `lease_contract`, `cd_certificate` |
| 6 | `attach` | `attach_documents` | `attach_confirmation` |
| 7 | `fees` | `approve_fees` | `fee_decision` |
| 8 | `payment` | `pay_sadad` | `payment_receipt` |
| 9 | `payment_check` | `verify_payment` | `payment_status` |
| 10 | `tracking` | `track_request` | `issued_status` |
| 11 | `license` | `download_license` | `license_file`, `new_expiry` |
| 12 | `archive` | `close_case` | `archive_record` |

Statuses (`StageStatus`, `app/services/stages.py`): `not_started`, `running`, `needs_human`,
`done_with_proof`, `blocked` (a handed-off step whose missing proof only the robot can
give), and `not_applicable` (stages never reached in a case a Masar closure ended).

Out of scope here (design §4, §5 and later PRs): the 5-day document deadline
(`deadline_at` is always null), upload links, the needs-action page, the operator console.

## 2. Roles
From `app/authz.py` POLICY; nothing new was added.

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| every role with `cases:read` | `cases:read` | the stages, statuses and proofs of cases in its branch scope | - |
| task roles (`TASK_ROLES`) | `tasks:complete` | their tasks with `stage_no` | «تم» on their own task, only with the stage's proof |
| `licensing_manager` | `tasks:complete`, `tasks:complete_escalated` | tasks handed back by a robot or by the engine's gate | close a hand-off with an evidence file; record a Balady submission made by hand |
| `admin` | global admin (`require_global`) | the renewal versions | switch the tenant to v5 |

## 3. API endpoints

| Method and path | Guard | Request | Response schema | Notes |
|---|---|---|---|---|
| `GET /api/v1/cases/{case_id}` | `require("cases","read")` | - | `CaseDetail` | new: `template_version`, `stage`, `current_stage` (`StageBrief`), `stages` (`StageOut[]`), `stage_total`; null on v3/v4 cases |
| `GET /api/v1/cases` | `require("cases","read")` | - | `CaseItem[]` | new: `template_version`, `stage` (`StageBrief`) |
| task lists and the case timeline | unchanged | - | `TaskOut` | new: `stage_no` |
| `POST /api/v1/tasks/{task_id}/complete`, hand-off decisions | unchanged | unchanged | unchanged | new refusal: 409 `code: proof_missing` |
| `POST /api/v1/tasks/{task_id}/portal-submission` | `require("tasks","complete")` | `PortalSubmissionIn` (`portal_request_no`, `submitted_at`, `document_id`, `note`) | `TaskOut` | stage 3 by hand, on a handed-off `submit_renewal` task of a staged case |
| `POST /api/v1/tasks/{task_id}/complete` | unchanged | `TaskComplete.new_expiry_date` (new, optional) | `TaskOut` | closing a handed-off `download_license` by hand: the new expiry date (after today, the Riyadh day); 422 on any other task |
| `POST /api/v1/tasks/{task_id}/proof-recheck` | `require("tasks","complete")`, then the hand-off's assignee or `tasks:complete_escalated` | - | `TaskOut` | a handed-off step whose missing proof only the robot can read (Nafath) goes back to the agent as `pending` and a new run of the step's robot is queued in the same transaction (also after three failed runs); 409 when the reading is stored, not a hand-off, another kind of step, or no active robot can read it (nothing changes) |
| `PUT /api/v1/admin/renewal-versions/{kind}` | unchanged | `{"version": 5}` | unchanged | 409 with the Arabic list of what is missing |

`StageOut`: `no`, `display_no`, `key`, `name_ar`, `status`, `proof[]` (`StageProof`),
`deadline_at`, `started_at`, `finished_at`, `due_at`, `assignee`, `done_by` (`StageDoneBy`:
`kind` person / robot / system, `name`). People appear by display name only, never by email
(`stage_proof.display_name`). `StageProof`: `kind`, `label_ar`, `state` (present / missing),
`value`, `document_id`, `robot_run_id`, `at`, `by`, `filename`, `content_type`, `reason`.
A file is fetched through the existing documents route by `document_id`; no URL is stored.

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | unchanged |
| 403 | the role lacks the action; a hand-off that is not the caller's | unchanged |
| 404 | missing, or outside the caller's branch scope or tenant | unchanged |
| 409 | `proof_missing`: a staged step finished by a person without its proof; `portal-submission` on another step, a step still with the robot, a closed case; the v5 switch while something is missing | «لا تكتمل خطوة «…» دون إثباتها. الناقص: …»; «لا يمكن تفعيل الإصدار 5 قبل إعداد: …» |
| 422 | invalid body; a submission time in the future or before the case opened; a `document_id` that is not a `portal_screenshot` of the same case | Arabic, `app/services/portal_submission.py` |
| 429 | rate limit; `Retry-After` header | unchanged |

## 4. Data touched
Migration `0031_renewal_stages` (downgrade refuses, with counts, while a staged template
step, a by-hand request or a robot row of the new actions exists).

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `template_steps` (`stage`, `proof`) | written by `ensure_template` for v5 only | tenant | - |
| `cases` (`portal_request_no`, `portal_submitted_at`) | written by `portal_submission.record` | tenant + branch scope (`locked_task`) | `case.portal_submission` |
| `tasks` | handed back by the engine's gate (`stage_gate.hold`) | tenant | `task.proof_missing` |
| `audit_log` | the archive record, ids only (`stage_gate.archive`) | tenant | `case.archive` |
| `robot_definitions`, `robot_runs` | actions `read_nafath_status`, `attach_documents`; the two v5 robots are seeded **inactive** | tenant | unchanged |
| `documents` | kinds `portal_screenshot`, `cd_certificate` accepted from a person | tenant + case | unchanged |
| `masar_requests`, `robot_run_steps` | read as proof | tenant + case | - |

Three layers enforce the rule: a person's finish (`stage_proof.require` in
`human_tasks.complete_task` and `handoff.close_handoff`), a robot's result
(`stage_proof.result_problems` in `robot_results`: the run fails), and the engine
(`stage_gate.hold` before a later stage starts or the case closes).

Follow-ups (findings on PR #164):
- **Stage 12 by a person.** When the agent hands `close_case` to a person, their close
  writes the archive record in the same transaction if every other stage is proven
  (`stage_gate.archive_on_close`); a hand-off's close locks the case and task rows and
  reads them again (one decision per hand-off); `archive()` locks the case row, reads it again and writes once; a case
  cancelled or closed meanwhile is not archived and the close is refused (409).
- **Stage 11 by hand.** A file never stands for `new_expiry` (`stage_proof.VALUE_KINDS`):
  the person gives `new_expiry_date`, it is stored with the decision
  (`tasks.check_result`), `renewal.new_expiry` prefers it, and the asset takes it when
  the case closes (`asset.renewed`).
- **Stage 4.** `blocked` only while the robot's reading is missing; with it stored the
  person closes the task (`needs_human`). `proof_recheck.recheck` is the way back to the
  robot (`task.proof_recheck`, with the id of the run it queued). In lists (`CaseItem.stage`) the status is computed from
  open tasks alone and may say `blocked` where the case detail says `needs_human`.
- **Robot callback.** A `done` result refused for missing proof is stored `failed`; the
  same callback sent again is 409, by design (contract §5.3).

Robot contract: reserved actions, `ROBOT_CONTRACT_VERSION` stays 3
(`docs/rpa/BALADY_ROBOT_CONTRACT.md` §0, §2, §4). The Balady request number is the existing
`request_number` output of `submit_renewal`.

## 5. UI screens and states
web: the stage screens are not built (plan: `web/docs/renewal-stages-ui-plan.md`). Built:

- **The task form, stage 11 by hand** (`/tasks` and the case's task panel,
  `web/src/components/tasks/task-action-form.tsx`). When the handed-off task belongs to
  stage 11 (`TaskOut.stage_no`; `web/src/lib/task-new-expiry.ts`), the form shows a
  required date field «تاريخ انتهاء الرخصة الجديد» under the reason and sends it as
  `new_expiry_date`. The button stays disabled, with the reason under the field, until the
  date is a calendar day after today in Riyadh. No other task shows or sends the field
  (the API answers 422 to it). The API's own 409 / 422 text is shown as it comes.
  Tests: `web/src/lib/task-new-expiry.test.ts`.

## 6. Tests that prove it

| What | Test |
|---|---|
| Template: 14 steps, 12 stages, proof kinds; statuses and API fields; display names; archive; Nafath; closure → `not_applicable` | `tests/test_renewal_v5_stages.py` |
| v3 and v4 cases: no stages, close without proof, robot results as before | `tests/test_renewal_v5_stages.py::test_v3_and_v4_cases_have_no_stages_and_close_without_proof`, `::test_a_v3_robot_result_is_accepted_as_before` |
| Another tenant and another branch: 404 | `tests/test_renewal_v5_stages.py::test_another_tenants_v5_case_is_a_404`, `::test_a_v5_case_outside_the_branch_scope_is_a_404` |
| «تم» without proof 409; by-hand evidence; robot-only Nafath reading; the engine's gate; robot results; stage 3 by hand (403 / 409 / 422) | `tests/test_renewal_v5_proof.py` |
| Switch: default 3, v4 works, v5 409 with the list, new cases only, other tenant | `tests/test_renewal_v5_switch.py`, `tests/test_renewal_switch.py` |
| Handed-off `close_case` + archive once, none for a case cancelled meanwhile; by-hand download needs the date and renews the asset; Nafath status and recheck (403 / 404 / 409); repeated refused result 409 | `tests/test_renewal_v5_followups.py` |
| Migration up and down, the refused downgrade | `tests/test_migrations.py::test_0031_downgrade_refuses_while_a_staged_template_is_stored` |
| Route guard, audit, error codes, OpenAPI | `tests/test_route_guards.py`, `tests/test_audit_api.py`, `tests/test_api_errors.py`, `tests/test_openapi_export.py` |

## 7. Security notes
- Scope: every read goes through the existing case and task lookups (tenant + branch scope,
  out of scope = 404); the new route locks the task the same way. Tests above.
- Proof items carry ids, display names and file names; no email address, no storage key, no
  URL. The archive audit row holds ids only.
- `PortalSubmissionIn`: `extra="forbid"`, bounded and pattern-checked request number,
  offset-aware time, `DbId`; the screenshot must be a document of the same case and tenant.
- A person can never stand in for the robot's Nafath reading (`ROBOT_ONLY_KINDS`).
- No new dependency, secret, URL or rate-limit change.

## 8. Known limits and follow-ups
- Stage keys: the design names none; 8 come from the UI plan, and `submit`, `fees`,
  `payment`, `payment_check` were added here. The owner may rename them before the web uses
  them.
- A new Nafath reading after `proof-recheck` needs an active `read_nafath_status` robot; no
  UiPath process implements that action yet.
- `request_documents` (stage 5) is a human step; the automatic skip when valid documents are
  already stored is not built. `attach_documents` gets no input beyond the standard one.
- Not built: the 5-day deadline, upload links, the needs-action page, the operator console,
  `current_stage` on the live stream event, a `missing[]` array in the switch's 409 body,
  tenant contacts in the switch check, the 10-stage no-Masar variant (`display_no` and
  `stage_total` are already computed generically), dashboard counts by stage.
- Deploy order: the worker and the API go out together before v5 is switched on for a
  tenant. A worker older than the follow-ups does not read a `new_expiry_date` given by hand
  and would close the case without renewing the asset.
- The web form knows the license stage by its number (11): `TaskOut` has no step key and no
  "needs the expiry date" flag. A flag from the API would be safer than the number.
- `proof-recheck` queues the run through the account queue of `robots.py`. That queue's
  known gap is unchanged: a run queued at the moment the account's running run finishes can
  miss the promotion and waits for the next run on the account, or for an operator's cancel.
- Downgrading `0031` needs the seeded (inactive) v5 robot definitions removed by hand first.
