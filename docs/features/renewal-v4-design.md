# Renewal v4 — Masar clearance before the Balady submission (design)

> Status: **built** in part: PRs 1–3 (outcomes, robot clients, batch robots) and PR 4a
> (template v4, per-tenant switch, waiting stages; `renewal-v4.md`); PR 4b (manual reply,
> closure decision) next. Approved design below. Owner decision
> (Mohamed, 2026-12-20): add the Masar steps before the Balady renewal. Read with
> `docs/DESIGN.md` §2–§5, `docs/rpa/BALADY_ROBOT_CONTRACT.md`,
> `docs/features/renewal-submit-first.md` (v3).

## 0. The real-world flow (from the owner)

1. **Masar robot** (exists, UiPath, attended, daily batch) opens a "طلب سداد مدفوعات حكومية"
   request in Masar for every license with ≤ 90 days left and returns the request number.
   Masar routes the request to the evictions officer.
2. **Evictions officer** (a person, outside the platform) answers in Masar: is the branch
   to be closed or not.
3. **Reply robot** (being built, daily batch) reads the Masar inbox, renewal requests only,
   and reads the answer.
4. a. **No closure** → the Balady robot submits the renewal (`submit_renewal` as today, with
   the Civil Defense guard before it), then the rest of v3.
   b. **Closure** → a person's decision (licensing manager): transfer the license or cancel
   it. The case closes with that decision, audited. **Nothing disables the branch
   automatically.**

## What exists today (survey)

| Area | Today | Matters for v4 |
|---|---|---|
| Templates | `TemplateDef`/`StepDef` in the adapter (`app/portals/adapters/balady.py`), written to `workflow_templates`/`template_steps` by `ensure_template`; a stored version is never rewritten, a new version deactivates the old one, **running cases keep their version** | v4 is a new version; v2/v3 cases go on unchanged |
| Engine | `app/services/engine.py` `step_case`: `next_step` = the first step by `seq` with no non-cancelled task. Strictly linear. `skipped` tasks count as taken (used by `_skip_unserved`) | No branching today. The `skipped` state is the hook for the smallest branching design (§b) |
| Workflow | `workflows/case.py`: a loop of `step_case` → check / wait (signal or timer) → closed. Rules live in the activity | No workflow code change needed: branching lives in `step_case` |
| SLA | `app/services/sla.py`: stages at 50/100/150% of `due_at`, **person steps only** (`human`, `approval`), calendar time, `tasks.sla_stage` | The 3/5 business-day wait is on a **robot** step: needs a small extension (§e) |
| Robots | `robot_runs` per task: attended, one-time callback token (SHA-256), account lock (one ready/running per portal account), queue, heartbeat, 3 failures → licensing manager. Push model: the platform starts each run | Batch robots are **pull**: a new caller type and new endpoints (§c). No change to attended runs |
| Robot contract | `BALADY_ROBOT_CONTRACT.md` v3, `orchestrator/contract.py` | Masar gets its own contract file and version (§c, §i) |
| License status | `in_renewal` set by `renewal_status.mark_submitted` when `submit_renewal` ends; `status_before_renewal` restores it on cancel | Unchanged (§f) |
| Authz | Casbin roles in DB; `robot_operator` has `robots:run`. No machine (non-user) callers except run tokens | Robot client tokens are new (§g) |

## a) Template v4

`balady_renewal` **version 4** (adapter `balady`). New steps first, then v3's steps renumbered.

| seq | key | Arabic name | type | role / robot | SLA | next |
|---|---|---|---|---|---|---|
| 1 | `masar_clearance_request` | فتح طلب إفادة الإخلاء في مسار | `robot` (batch) | Masar robot (`masar_open_request`) | 1 day (business) | → 2 |
| 2 | `masar_clearance_reply` | انتظار إفادة الإخلاء | `robot` (batch) | reply robot (`masar_read_reply`) | wait 3 / 5 business days (§e) | outcome `no_closure` → 4; `closure` → 3 |
| 3 | `closure_decision` | قرار الإغلاق: نقل الرخصة أو إلغاؤها | `human` | `licensing_manager` | 2 days | outcome `transfer` / `cancel` → **end** |
| 4 | `submit_renewal` | الدخول وتقديم طلب التجديد | `robot` (attended) | as v3 (Civil Defense guard before it) | 1 day | → 5 |
| 5–11 | `nafath_approval` … `close_case` | as v3 steps 2–8 | as v3 | as v3 | as v3 | linear |

- The step keys of v3 do not change, so every rule keyed on a step key (`SUBMIT_STEP`,
  Nafath, `dependency_guard`, `needs_status_check`, the agent's strategies, the
  `steps-by-key` tests of #118) keeps working without edits.
- **v2 and v3 cases keep their version.** `ensure_template` already deactivates the old
  active version and never rewrites a stored one; a case points at its `template_id`. Only
  cases opened after **the tenant is switched to v4** use v4. No data migration of running
  cases.
- One template kind (`balady_renewal`), no separate "Masar" template, so a license has one
  renewal case from 90 days to the new expiry, and the dashboards count it once. The kind
  has two versions in code, **one active per tenant** (next bullet).
- **Rollout switch, per tenant.** Today the registry has one definition per kind
  (`app/portals/registry.py` `template_def(kind)`), the trigger link resolves to it
  (`app/services/case_triggers.py`), and `ensure_template` deactivates the older version
  of a tenant whenever a newer one is written, so simply bumping the adapter to v4 would
  move **every** tenant. PR 4 therefore:
  - **adapter shape** (PR 3, before v4 exists): `PortalAdapter` gains
    `template_versions: tuple[TemplateDef, ...]` beside `template` (the default version),
    `extra_accounts: tuple[AccountSpec, ...]`, and `RobotSpec.account_key` (default: the
    adapter's account). The registry is keyed by **(kind, version)**: `_check` and
    `PortalAdapter.problems()` accept the same kind at different versions, refuse a repeated
    (kind, version), and check each robot's `step_key` against the steps of **all** the
    adapter's versions and its `account_key` against its accounts; `templates()`,
    `template_def(kind, version=None)`, `templates_for`, `robot_steps()`,
    `definitions_by_step` and `case_triggers.compatible_robots` become version- and
    account-aware. `app/portals/base.py` keeps its own `ROBOT_ACTIONS` copy: both lists
    (there and `app/models/robots.py`) are widened together, with a test that they match;
  - **explicit opt-in, never implied:** a per-tenant setting `case_settings.
    balady_renewal_version` (3 by default) that only an admin action changes
    (`python cli.py renewal-version --tenant … 4` or an admin route, `robots:manage`,
    audited). It refuses 4 unless the tenant has the `masar_main` account and an active
    robot client for both Masar actions. `ensure_robot_setup` and `seed_base` **never**
    create `masar_main` or the Masar robots; the same admin action does;
  - one resolver, `renewal_template_for(session, tenant_id)`, reads that setting;
    `ensure_templates`, case opening and the trigger link all go through it, so a tenant
    only ever writes (and activates) the version it is on;
  - tests: a tenant on 3 opens v3 and never stores v4; `seed`/`ensure_robot_setup` alone
    never switch a tenant; switching makes the next case v4 and deactivates v3 for that
    tenant only; running v3 cases go on.
  The demo tenant and the tests stay on v3 until the owner switches them.

## b) Branching: an outcome chooses the next step

**Today the engine cannot branch.** Smallest addition, without touching v2/v3:

1. `template_steps.next_by_outcome` (JSON, nullable; `StepDef.next_by_outcome:
   tuple[tuple[str, str], ...] | None`, frozen). A map `outcome → step key | "end"`.
   NULL = linear, exactly as today. v2/v3 rows stay NULL. `ensure_template`'s field
   comparison (`_step_fields` and `expected`) is extended with **every** new step field
   (`next_by_outcome`, `outcomes`, and later `wait_stages`), so a stored v2/v3 row (all
   NULL) still matches and a changed v4 field is caught.
2. `tasks.outcome` (String 32, nullable): the outcome a finished task reports, from a
   closed list per step (`StepDef.outcomes`, stored with the step). **Write paths:**
   - step 2 (`masar_clearance_reply`): the reply robot's result (§c) or the manual reply
     (§e) sets `closure` / `no_closure` and completes the task in one transaction;
   - step 3 (`closure_decision`) is a `human` step, not an `approval` (approve/reject does
     not fit two business outcomes, and a reject would hand it back to the same licensing
     manager). It is completed through the existing "تم التنفيذ" completion with a new
     optional body field `outcome`; a mandatory note says why.
   - A step with `outcomes` cannot be completed without one: missing or not in the list →
     **422** in Arabic, nothing changes. A step without `outcomes` refuses the field (422).
     So a `done` task of such a step always has an outcome.
3. Where: `current_task()` sees open tasks only, so the branch is evaluated in `_step`
   **when there is no open task, before `next_step()`**: take the `done` task of the
   highest-`seq` step that has a task; if that step has `next_by_outcome` and no step after
   it has a task yet, branch. Existing `skipped` rows after it mean "already branched", so a
   second `step_case` does nothing (idempotent). Then:
   - the target is `next_by_outcome[task.outcome]`. Defensive only (the write path above
     makes it impossible): a `done` task with no usable outcome is never re-opened and
     never guessed; the engine moves nothing, logs an error with the request id, raises a
     critical alert to the licensing manager and waits (a data fix by the owner);
   - every step between the current one and the target (by `seq`) gets a task in state
     **`skipped`** with `note = "branch:<outcome>"`, in the same transaction, audited
     (`task.skip`, reason `branch`, outcome, from/to step keys) and one timeline entry;
   - `"end"` skips every remaining step, and the case closes through `close_case` with
     `cases.outcome` set (new nullable String 32: `transfer` / `cancel`). `close_case`
     skips `renewal.apply_new_expiry` and `expiry_missing.mark` when `cases.outcome` is
     set: no renewed license is expected.
   - The existing `next_step()` then finds the target naturally (skipped tasks count as
     taken), so the rest of the engine, the unique open-step index and the idempotency of
     `step_case` are unchanged. A second `step_case` sees the skipped rows and does nothing.
4. Only forward jumps are allowed (target `seq` > current `seq`); checked in a unit test
   over every registered template, so a loop cannot be written.

**Timeline.** One `agent_steps` row by the `workflow` tool, decision `info`:
«إفادة الإخلاء: لا إغلاق ← تقديم طلب التجديد» / «إفادة الإخلاء: إغلاق ← قرار مدير التراخيص»,
with the Masar request number. The skipped steps show greyed with «تُخطّيت (المسار: …)».
The closed case shows «أُغلقت بقرار: نقل الرخصة» or «… إلغاء الرخصة» with the person and the
note. The API adds `outcome` to the task and case views (additive; that PR regenerates
`openapi.json`, `web/src/types/api.d.ts` and `web/src/schemas/generated/*.gen.ts`); the web
screens come in their own PR.

## c) Batch (pull) robot contract

Attended runs are pushed by the platform per task. The Masar robots run once a day over
many licenses, so they **pull** their work and **report per item**.

**Endpoints** (under `/api/v1/rpa/batch`, robot client token only, never a user session):

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/rpa/batch/{action}/work` | Claim the items waiting for this action (`{"limit": N, "request_key": "…"}`) |
| `POST` | `/rpa/batch/{action}/results` | One result per item, up to 100 items per call |

`action` ∈ `masar_open_request`, `masar_read_reply` (closed list; another → 404).

**Authentication:** `Authorization: Bearer <robot client token>` (§g). The token row gives
the tenant and the actions it may use; the path's action must be one of them (else 403,
audited). No tenant in the path or the body.

**Work (`POST`, it changes state: it claims).** `limit` default 50, max **200** (above →
422). `request_key` (≤ 64, the robot's run id) makes the call idempotent: the same key
within the lease returns the **same** `claim_id` and items, and counts no new attempt, so a
timeout and retry or a restart does not burn attempts. Returns:
```json
{"claim_id": "c_...", "claimed_until": "2026-12-21T06:00:00Z", "contract_version": "1",
 "items": [{"work_id": 812, "branch_name": "…", "branch_code": "RYD-003",
            "license_number": "…", "civil_defense_permit_no": null,
            "expiry_date": "2027-03-18", "masar_branch_name": null,
            "masar_request_no": null, "attempt": 1}]}
```
- For `masar_open_request`: open tasks of step 1 with no Masar request yet. For
  `masar_read_reply`: open tasks of step 2, each with its `masar_request_no`, so the reply
  robot reads **only these requests** in the inbox (renewals only).
- **Claim (lease):** the returned tasks get `batch_claim_id` + `batch_claimed_until`
  (default 4 h, `RPA_BATCH_CLAIM_HOURS`). A claimed item is not returned to another call
  until the lease ends. The robot must not act on an item after `claimed_until`.
- **Failures, `masar_open_request` only:** `attempt` counts **leases that expired without
  any result** plus `failed` results (a repeated work call with the same `request_key` is
  not a new lease); at 3 the task goes to the licensing manager (same rule as three failed
  attended runs).
- **`masar_read_reply` is different:** no answer yet is the normal state for days. The
  robot reports such an item as `no_reply`; it is acknowledged, the claim is released, and
  nothing counts as a failure. An item claimed and never reported is simply offered again
  the next day. The wait of step 2 is governed **only** by `wait_stages` (§e), never by
  claims.
- The exact item fields are the ones the Masar robot reads from Excel today (§i lists the
  question to the owner); nothing beyond them (data minimisation; the repo is public, the
  fields are not).

**Results (`POST`).** Body:
```json
{"claim_id": "c_...", "contract_version": "1", "robot_version": "2.0.0",
 "items": [
   {"work_id": 812, "status": "done", "masar_request_no": "…"},
   {"work_id": 813, "status": "failed", "error_code": "LICENSE_NOT_FOUND",
    "error_message": "…"}]}
```
For `masar_read_reply` an item is `{"work_id": 905, "masar_request_no": "…", "status": "done",
"closure": "yes" | "no", "reply_text": "…" (≤ 2000 characters),
"replied_at": "2026-12-22T09:15:00+03:00"}`, or `{"masar_request_no": "…",
"status": "no_reply"}` (keyed by the request number, not `work_id`, since the robot finds
it in the inbox). `replied_at` is required with `done`: Gregorian ISO 8601 with an offset.
The robot converts what Masar shows; a Hijri, partial or unreadable date → verdict
`invalid` with an Arabic `detail`, nothing stored (the item comes back the next day).
Reply items carry the `work_id` they were claimed with, like step-1 items: the platform
checks `work_id` belongs to this tenant, to step 2, to this `claim_id`, **and** that its
`masar_request_no` is the number reported; otherwise `invalid`. A reply robot cannot report
without having called `/work` first.

Answer: HTTP 200 with **one verdict per item**, never all-or-nothing:
`recorded`, `acknowledged` (`no_reply`), `already_recorded` (same item, same values:
idempotent repeat), `conflict` (a different value for something already recorded),
`case_closed` (§d), `unknown`, `invalid` (with an Arabic `detail`). Each item is its own transaction, so one bad item does not drop
the others. A `contract_version` other than the platform's → 409 for the whole call
(as `ROBOT_CONTRACT_MISMATCH`), nothing stored.

**Idempotency (one Masar request per case on the platform; see Known limits for Masar itself).**
- Platform side: one Masar request per case (§d unique index). A second `done` for the
  same `work_id` with the same number → `already_recorded`; with another number →
  `conflict`, the first stays, an alert goes to the licensing manager, audited.
- Robot side, the real risk: the robot opened the request in Masar but its report was lost
  (network, crash). Two defences: (1) the item stays claimed until the lease ends, so the
  next daily run does not see it the same day; (2) when it comes back with `attempt > 1`,
  the robot **must first search Masar for an open request of this license** and report
  that number instead of opening a new one (as `check_existing_request` in Balady). The
  robot also reports **each item right after it is opened**, not at the end of the batch.
- **What one result item writes, in its own transaction** (batch results never go
  through `robots.finish_run`, `after_finish` or `awaits_check`, so no agent check starts
  and the task is completed by the result itself):
  - a `robot_runs` row written directly as finished: `mode = batch`, `provider = uipath`,
    `robot_definition_id` = the Masar robot of the action, `portal_account_id` =
    `masar_main`, `requested_by` = NULL (the robot client's key goes in `result_json` and
    the audit actor), status `done`/`failed`, `robot_version`, `contract_version`, no
    tokens, never `ready`/`running` (the account lock index is not involved);
  - step 1 `done`: a `masar_requests` row, the task `done` (`completed_at`), a timeline
    entry «فُتح طلب مسار رقم …», audit `masar.request_opened`, `events.emit` (ids only);
  - step 2 `done`: `masar_requests` replied, the task `done` with its `outcome`, timeline,
    audit `masar.reply`, emit; the engine then branches (§b);
  - `failed`: the run row, timeline with the Arabic reason, audit; the task stays open.
- `request_run` (the "تشغيل الروبوت" button, `POST /tasks/{id}/robot-run`) refuses a task
  whose robot definition is `mode = batch` (409 in Arabic), and the case page shows no
  button for it: batch steps show «ينفذها روبوت الدفعة اليومية».

## d) The Masar request number

New table `masar_requests` (`TenantScoped`):

| column | |
|---|---|
| `id`, `tenant_id` | |
| `case_id` FK, `task_id` FK (step 1) | |
| `request_no` String(64) | validated: digits/letters/`-`, ≤ 64 |
| `state` | `opened` → `replied` |
| `closure` Boolean NULL | NULL until the reply |
| `reply_text` Text NULL, `replied_at`, `opened_at`, `opened_run_id`, `reply_run_id` | |

- `UNIQUE (tenant_id, request_no)` and `UNIQUE (tenant_id, case_id)`. One request per case
  in v4's first version: if Masar rejects or closes the request without an answer, the
  licensing manager handles the case by hand (Known limits).
- A number is unique per tenant, not globally (two tenants may use the same Masar).
- Reply robot verdicts: unknown number for this tenant → `unknown` (nothing stored, audit
  `masar.reply_refused`, warning log, no case touched; never a 404 that leaks whether
  another tenant has it); already `replied` with the same answer → `already_recorded`;
  with a different answer → `conflict` (the first answer stays; the licensing manager gets
  an alert to look in Masar); a number whose case is no longer active (cancelled or
  closed) → `case_closed`: the answer **is stored** on `masar_requests` (state `replied`,
  `closure`, `reply_text`) with the note «وصلت الإفادة بعد إغلاق الحالة», audited
  `masar.reply_late`, and a closure answer raises an alert to the licensing manager. The
  case does not move, but an answer is never dropped without a trace.
- The reply sets `tasks.outcome` of step 2 (`closure` / `no_closure`) and completes it;
  the engine then branches (§b).

## e) Waiting and escalation

Step 2 waits for a person outside the platform. Today's SLA works on person steps in
calendar time; v4 adds:

- `StepDef.wait_stages` (for a robot step that waits on a reply): stage 1 after **3
  business days** → a ticket (notification + action-list item) to the licensing manager
  «لم تصل إفادة الإخلاء لطلب مسار رقم …»; stage 2 after **5 business days** → escalation:
  the case becomes `escalated`, the step is shown red, the licensing manager and their
  manager are notified. The task stays open for the robot; it does not move.
- **Business days:** Sunday–Thursday (Saudi week); official holidays from a tenant list
  (empty at first, admin-edited later; noted as a limit). Computed in `app/rules.py`
  (pure, takes `today`), unit-tested across weekends.
- **Settings:** the two numbers are per-tenant settings (`case_settings`, admin only,
  audited, bounds 1–30, stage 2 > stage 1), defaults 3 and 5. The engine reads them when
  it computes the next wake-up, so a change applies to waiting cases at their next step.
- **Manual reply:** after stage 1 the licensing manager may record the reply by hand
  (outcome + mandatory note + optional screenshot of the Masar answer), audited as theirs.
  This covers the reply robot being down; the robot's later report of the same answer is
  `already_recorded`, a different one is `conflict`.
- `tasks.sla_stage` keeps the stage reached, so a ticket is never sent twice.

## f) License status

- `in_renewal` («قيد التجديد») starts at `submit_renewal`, unchanged
  (`renewal_status.mark_submitted`).
- Before that, while a v4 case is on steps 1–2, the license **shows** «بانتظار إفادة
  الإخلاء». Recommendation: a **derived display state** from the open case's current step,
  not a new stored status. It needs no migration, no restore logic and cannot get out of
  step with the case. The license list, the license page and the dashboard read it from
  the case. Step 3 shows «بانتظار قرار الإغلاق».
- A closure decision never disables a branch. `cancel` does not change the license
  status by itself: the person changes it by hand through the existing
  `POST /assets/{id}/status` (preview, audit). `transfer` **moves the license to another
  branch** in the decision's transaction (§j.5).

## g) Security

- **Robot client tokens** (new table `robot_clients`, `TenantScoped`): `key`, `token_hash`
  (SHA-256 hex, rule 5), `actions` (closed list, at least one), `is_active`, `created_by`,
  `last_used_at`, `expires_at` (≤ 1 year). Created and rotated by an admin
  (`robots:manage`) through the CLI or an admin endpoint; the token is shown **once**,
  never stored or logged in clear. Revoking = `is_active = false`.
- **Least privilege:** a token reaches only `/rpa/batch/{its actions}`. It is not a user:
  it cannot call any other route (`get_principal` refuses it), and it reaches only its own
  tenant's rows. One tenant per token.
- **Input checks (rule 1):** `limit` ≤ 200; ≤ 100 items per results call; body ≤ 1 MB
  (worst valid call: 100 replies × 2000 Arabic characters ≈ 400 KB UTF-8 + JSON ≈ 450 KB,
  so a legal call always fits);
  `request_no` pattern and length; `closure` ∈ yes/no; `replied_at` ISO 8601 with offset,
  not in the future and not before the request was opened; `reply_text` ≤ 2000 chars, stored
  as text, never rendered as HTML; `error_code` from the contract's closed list;
  `work_id` must be a task of this tenant, of this action's step, claimed by this
  `claim_id` (else `invalid`).
- **Rate limits (rule 8):** per token, e.g. 30 calls / minute on both routes; 429 in
  Arabic.
- **Audit (rule 10):** every recorded item (`masar.request_opened`, `masar.reply`), every
  refused item (`unknown`, `conflict`, `invalid`), every 401/403 by token, token
  create/rotate/revoke, the closure decision (`case.closure_decision`), and the manual
  reply. Actor = the robot client's key, or the person.
- **Tests (rule 12):** no token, wrong token, revoked, expired, other tenant's work_id,
  action not allowed, a user session on the batch routes, a robot token on a user route.
- TLS outside localhost (rule 7): the production check that refuses `http://` callback
  URLs also covers the batch base URL. Errors: Arabic 500 with request id (rule 9).
- PRs touching tokens owe a Codex round after 2026-12-22 (`docs/REVIEW_GATE.md`).

## h) Implementation PRs, in order

| # | Branch | What | Size | Risks |
|---|---|---|---|---|
| 1 | `feat/backend-step-outcomes` | `template_steps.next_by_outcome` + `outcomes`, `tasks.outcome`, `cases.outcome`, the `outcome` field on task completion (422 rules; `openapi.json` and the two generated web outputs), branch skipping in `step_case`, `close_case` without renewal for an outcome close, forward-only test; migration 0023. No template uses it yet. This file becomes the 8-section feature handoff (`TEMPLATE.md`) | M (~250 lines + tests) | Engine regression: covered by keeping v2/v3 NULL and the existing engine tests unchanged |
| 2 | `feat/backend-robot-clients` | `robot_clients` table, hash, create/rotate/revoke (CLI + admin route), principal type that only batch routes accept, audit, rate limit, unauthorized tests; migration 0024 | M | Security control: a non-Claude round, Codex owed. A mistake here opens the API to a machine caller |
| 3 | `feat/backend-masar-batch` | `masar_requests`, batch `work`/`results` for both actions, claims, idempotency verdicts, per-item `robot_runs`, `MASAR_ROBOT_CONTRACT.md` v1, mock batch robot; `openapi.json` + `web/src/types/api.d.ts` + `web/src/schemas/generated/*.gen.ts`. **Migration 0025** also widens the CHECK constraints of `robot_definitions`/`robot_runs` (`ROBOT_MODES` + `batch`, `ROBOT_ACTIONS` + `masar_open_request`, `masar_read_reply`); its downgrade refuses with a clear message while batch rows exist. **Adapter and registry:** the multi-version, multi-account shape of §a (`template_versions`, `extra_accounts`, `RobotSpec.account_key`, registry keyed by (kind, version), both `ROBOT_ACTIONS` lists); `ensure_robot_setup` writes each robot on its own `account_key` and `mode`, and skips Masar robots for a tenant without `masar_main`. **Owner answers §j.1–4:** branch matching (`branches.masar_branch_name` in 0025, `BRANCH_MATCH_UNCERTAIN` + candidates, the licensing manager's confirm-branch action, audited), the item fields, the Microsoft-account login, `work_id` on `no_reply` | L (split if > 400 lines) | Duplicate Masar requests if a report is lost (§c defences); per-item transactions |
| 4 | `feat/backend-renewal-v4` | Template v4 in the adapter beside v3, the per-tenant resolver (§a), wait stages + business days, manual reply, derived display state, the admin switch to v4, demo seed (opt-in); **§j.5 transfer** (`target_branch_id`, 404/409 rules, asset `branch_id` change with audit and both branches' timelines, and its six tests); **owner rule (2026-12-20), before v4 is enabled for any tenant:** `outcome_problems` refuses a branch whose target is a step inside the template (not `END`) when it jumps over an `approval` step, with a test; API changes regenerate `openapi.json` and the two generated web outputs. **Migration 0026:** `case_settings` table and `template_steps.wait_stages` (JSON, nullable) | L | Wrong tenants switched to v4 (resolver tests); holiday list empty at first |
| 5 | `feat/web-renewal-v4` (frontend session) | Timeline outcome and skipped steps, closure-decision task, manual reply form, «بانتظار إفادة الإخلاء», settings screen | M | Depends on 1, 3, 4 contracts |
| 6 | owner | Masar robot changes (§i), then the reply robot against the same contract | — | UiPath work outside the repo |

Each backend PR: tests, `pr-security-review`, `feature-handoff` (this file becomes the
feature file), review round, one PR at a time, merged before the next.

## i) Changes to the existing Masar robot (spec for Mohamed, not code)

Today the robot reads a daily Excel sheet and writes results back to it. To work with the
platform:

1. **Input:** instead of the Excel sheet, at the start of the daily run call
   `POST {base_url}/api/v1/rpa/batch/masar_open_request/work` with
   `{"limit": 50, "request_key": "<this run's id>"}` (send the same key on a retry) and header
   `Authorization: Bearer <token>`. The token is an Orchestrator **Credential asset**
   (`BW_Masar_Robot_Token`), never in the project or the Excel. Keep `claim_id`.
2. **Per item** (`items[]`), in order:
   - if `attempt > 1`: first search Masar for an open "طلب سداد مدفوعات حكومية" for this
     license; if found, report its number and do not open another;
   - otherwise open the request as today, read the request number;
   - **immediately** `POST …/masar_open_request/results` with that one item (`done` +
     `masar_request_no`, or `failed` + `error_code` + Arabic `error_message`). Do not wait
     for the end of the batch.
3. **Answers:** `recorded` / `already_recorded` → next item. `conflict` / `invalid` /
   `unknown` → log it with the item and go on (the platform has already alerted the
   licensing manager). HTTP 409 for the whole call (contract version) → stop the batch.
   HTTP 401/403 → stop and alert the RPA owner (token revoked or expired).
4. **Network:** timeout 30 s, 3 attempts (5 s / 15 s). If the result still fails, write the
   item and number to the Orchestrator log and a local fallback file, and stop opening new
   requests in this run (the next run's `attempt > 1` search finds it).
5. **Error codes** (closed list, the contract file fixes the Arabic texts):
   `LICENSE_NOT_FOUND`, `LOGIN_FAILED`, `PORTAL_UNAVAILABLE`, `PORTAL_CHANGED`,
   `UNEXPECTED_TERMS`, `SYSTEM_ERROR`, `BRANCH_MATCH_UNCERTAIN` (§j.1).
6. **Versions:** send `contract_version` (`"1"`) and `robot_version` (package version) in
   every results call.
7. **Never:** pay, accept terms, cancel or delete anything in Masar; never open a request
   for a license that the work list did not return.
8. **Lease:** do not open a request for an item after its `claimed_until`; stop the batch
   there and leave the rest for the next run.
9. **Reply robot (being built):** call `…/masar_read_reply/work`, look in the inbox **only**
   for the returned request numbers, and report each one: `done` with `closure` yes/no,
   the reply text and `replied_at` (Gregorian ISO 8601 with offset; convert Hijri), or
   `no_reply` when nothing came yet. One item at a time, with the same rules 3–8.

The owner's answers to the questions that stood here are §j.

## j) Owner answers (Mohamed, 2026-12-20)

These answers are binding and override anything above that differs.

1. **Choosing the branch in Masar.** A `done` result of `masar_open_request` also returns
   `masar_branch_name` (the name the robot chose in Masar's list) and `match_score`
   (0–1). After the first success the platform stores that name on the branch
   (`branches.masar_branch_name`, audited) and sends it in later items. When no name is
   stored and the robot's best `match_score` is **below 0.9**, the robot opens **no**
   request and reports `failed` with `error_code = BRANCH_MATCH_UNCERTAIN` and
   `candidates` (up to 5 `{name, score}`). The task goes to the licensing manager, who
   confirms the branch name (one of the candidates or typed, ≤ 200 characters); the
   confirmation is stored on the branch (audited) and the item is offered again on the
   next run with `masar_branch_name` set.
2. **Item fields, nothing else:** `branch_name`, `branch_code`, `license_number`,
   `civil_defense_permit_no` (the number of the branch's current `civil_defense` asset, or
   `null`), `expiry_date` (Gregorian, ISO date), `masar_branch_name` (when stored), plus
   the protocol fields `work_id`, `masar_request_no`, `attempt`.
3. **Masar login:** a Microsoft account held in an Orchestrator Credential asset, not
   Nafath. No Nafath task in the Masar steps.
4. **`no_reply` items include `work_id`** (the open round-3 nit), like every reply item;
   fixed in the PR 3 contract file.
5. **"Transfer" moves the old license to another branch** (a real data change):
   - `outcome = transfer` needs `target_branch_id`: an **active** branch of the **same
     tenant** within the user's **branch scope** (out of scope or another tenant: **404**);
   - the target already has a **current license of the same kind** → **409** in Arabic,
     nothing changes;
   - in the decision's transaction: the asset's `branch_id` changes, an audit row with
     before/after (`asset.transfer`), a timeline row on **both** branches, and the case
     closes with `outcome = transfer`;
   - the old branch is **not** disabled; the transfer on the Balady portal is done outside
     the platform;
   - tests: successful transfer, inactive branch, branch out of scope, other tenant, kind
     conflict, missing permission.

Where each answer lands: 1, 2, 3 and 4 in PR 3 (`feat/backend-masar-batch`, with
`branches.masar_branch_name` in migration 0025 and the confirm-branch action); 5 in PR 4
(`feat/backend-renewal-v4`), since `closure_decision` exists only in v4. PR 1 builds the
generic outcome mechanism they use.

## Known limits

- **Duplicate Masar request, residual risk.** The platform never stores two requests for
  one case, but it cannot stop the robot opening two in Masar if a robot outlives its
  lease while a later run claims the same item (the `attempt > 1` search only finds
  requests already created). Rule 8 of §i (stop at `claimed_until`) narrows it; a
  duplicate that still happens is closed by hand in Masar, and the second number reported
  gets `conflict` and an alert.
- **One Masar request per case.** A request that Masar rejects or closes without an answer
  is not re-opened by the platform; the licensing manager records the reply by hand (§e)
  or cancels the case. Allowing a second request (a `superseded` state and a partial
  unique index) is a follow-up if it happens in practice.
- After the owner approves this design, a `docs/DECISIONS.md` row records the decision and
  the open questions of §i.

- Official holidays are not known to the platform until the admin list exists; until then
  only weekends are excluded.
- The reply robot's inbox reading is the owner's; the platform trusts only numbers it
  issued work for.
- Unattended (Orchestrator queue) mode stays out of scope, as in the Balady contract.
