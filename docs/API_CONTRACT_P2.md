# API contract — P2 (Agent Core + RPA Bridge)

The frontend's (`web/`) requests for P2, with the owner's decisions (2026-12-05, re-scoped
2026-12-06 to "Agent Core + RPA Bridge"). The backend implements exactly these shapes and
regenerates `openapi.json` in the PR that adds each endpoint; **`openapi.json` is the source
of truth once it exists**. Data model: `docs/DESIGN.md` §9. Delivery order: DESIGN §11.

Sources reconciled here: the original Cases & Tasks contract (stash, 2026-12-05), the
frontend requests in PR #3 and PR #7, and the web mock types in
`web/src/types/provisional.ts` (field-name differences are listed at the end).

## Versioning

- **Every path in this document is under `/api/v1`** (`GET /api/v1/cases`, ...). The
  headings below keep the short form; `openapi.json` lists the full `/api/v1` paths only.
- **v1 changes are additive only** (one exception, next point): a new endpoint, a new
  optional request field, a new response field, a new enum value the client must tolerate. Removing or renaming a field or
  an endpoint, making an optional field required, or changing a type or a status code's
  meaning is **breaking**: it never lands in one PR but as expand–contract under `/api/v1`
  (add the new shape and deprecate the old one; `web/` moves; a later PR removes the old
  one: skill `api-change`, owner decision 2026-12-14).
- **The only removal of a `/api/v1` shape** is that last step: a shape that went through
  expand–contract. It is marked deprecated in `openapi.json`, no caller is left in `web/`
  or in the robots (a robot-contract shape also bumps `ROBOT_CONTRACT_VERSION` and waits
  for the robots' upgrade), and one release has passed since it was deprecated. No other
  `/api/v1` shape is removed or changed in place. The old unversioned aliases are a
  separate case (next point).
- **Deprecated aliases (since 2026-12-11):** the old unversioned paths (`/cases`, `/me`, ...)
  run the same handlers with the same permissions for **one release**, hidden from
  `openapi.json`. Each answer carries `Deprecation: true` and
  `Link: </api/v1/...>; rel="successor-version"` (RFC 9745; both exposed via CORS). They are
  removed only with the owner's approval, after `web/` has moved (set its API base to
  `<API>/api/v1`).
- **Robot callbacks** (`/rpa/runs/{id}/...`) answer at both `/rpa/...` (unchanged, not
  marked deprecated) and `/api/v1/rpa/...`. A robot moves by its `callback_base_url` alone
  (`RPA_CALLBACK_BASE_URL=<API>/api/v1`); the payload does not change
  (`docs/rpa/BALADY_ROBOT_CONTRACT.md` §5).
- Not versioned: `/docs`, `/redoc`, `/openapi.json` (off in production, `api/failsafe.py`).

## Conventions

- JSON, UTF-8. Dates `YYYY-MM-DD`; timestamps RFC 3339 in UTC with their offset
  (`2026-12-08T23:54:45.231456Z`). "Today" (`days_left`, SLA days, the 90-day opening) is
  the date in Riyadh (UTC+3): web/ shows times in Riyadh time.
- Every error has an Arabic `detail` (`ErrorOut`: `{"detail": "..."}`), except FastAPI's
  request validation, whose `detail` is a list of `{loc, msg, type}` (`ValidationErrors`): a
  **422** is either shape. openapi.json lists every status an operation can return: 401/403
  (and 503 when Keycloak is unreachable) on every operation with a token, 400 on every body
  that cannot be parsed, and 404/409/410/413/415/429/502 where they are raised
  (`api/errors.py`).
- **Request ids:** every response carries `X-Request-ID` (exposed via CORS). A client may
  send its own (8–64 characters of `A-Z a-z 0-9 . _ -`); anything else is replaced. A 500
  repeats it as `request_id` in the body: the user quotes it to support.
- **Rate limits** (`api/ratelimit.py`): every operation may answer **429** with
  `Retry-After` (seconds) and an Arabic `ErrorOut`. A signed-in user counts per user (reads,
  writes, admin writes and the certificate upload separately; the upload also per tenant
  per day); a caller without a valid token counts per client address. The web shows the
  message and retries after `Retry-After`, never in a loop.
- Lists: `limit` (default 50, max 200) and `offset` (default 0); the total number of
  matching rows is returned in the **`X-Total-Count`** response header (exposed via CORS).
- Authentication: Keycloak bearer access token (P1). Authorization is the platform's
  (Casbin, `app/authz.py`), **already in P2**: every endpoint requires a
  `resource:action` permission and is narrowed to the caller's branch scope
  (`principal.branch_scope(...)`). A case or task outside the scope is reported as **404**
  (not 403), so ids of other branches are not revealed.
- `assignee` / `completed_by` are always an object or `null`:
  ```json
  { "id": 12, "name": "أحمد", "email": "officer.ryd001@deraah.test" }
  ```
  `name` is the user's `display_name`, falling back to the email.

## Enums (published in `openapi.json`)

| Enum | Values |
|---|---|
| `AssetKind` | a string, **not a fixed enum** (P2.2): one Portal Adapter per portal adds its kind (`docs/ADDING_A_PORTAL.md`). Today `balady`, `civil_defense`, `commercial_register`, `signboard`, `other`. Read the list from `GET /asset-kinds`; an unknown kind in a filter → **422** |
| `CaseState` | `open`, `in_progress`, `waiting_human`, `escalated`, `closed`, `cancelled` |
| `TaskState` | `pending`, `assigned`, `submitted`, `checking`, `done`, `rejected`, `escalated`, `cancelled`, `skipped` |
| `TimelineState` | `TaskState` + `upcoming` (timeline only: a template step not reached yet) |
| `StepType` | `robot`, `human`, `approval`, `agent_check` |
| `AgentDecision` | `approved`, `rejected`, `retry`, `info`, `handoff_human` |
| `RobotRunStatus` | `queued` (waiting for the portal account), `ready` (holds the account; start it now), `running`, `done`, `failed`, `expired` (not started in time), `cancelled` |
| `RobotStepStatus` | `queued`, `running`, `success`, `failed` |

## Derived fields

| Field | Rule |
|---|---|
| `ref` | `BW-CASE-` + `cases.id` zero-padded to 6 digits (e.g. `BW-CASE-000123`); computed, not stored |
| `days_left` | `asset.expiry_date − today` (negative when expired) |
| `expiry_date` | the asset's current expiry date (updated by step 9 when the new license is issued) |
| `sla_ratio` | `(now − assigned_at) / (due_at − assigned_at)`; `null` if either is missing. Colors: ≥ 0.5 reminder, ≥ 1.0 overdue, ≥ 1.5 escalated (red) — DESIGN §5 |
| `overdue` | `sla_ratio >= 1` and the task is open (`assigned`, `rejected`, `escalated`) |
| `sla_stage` | the SLA stage `sla_ratio` has reached, from the server's own limits (`app/services/sla.py`): `0` none yet, `1` reminder (≥ 0.5), `2` overdue (≥ 1.0), `3` escalated (≥ 1.5); `null` without an SLA. Screens color by it instead of copying the limits (web #33) |
| `return_reason` | `check_result.reason` when the task is `rejected`, else `null` |

## Shared shapes

**CurrentStep**: `{ name, type: StepType, assignee: Assignee | null, due_at, overdue }`;
`null` when the case is closed or cancelled.

**Task**
```text
id, step_id, seq, step_name, step_type: StepType, requires_evidence: bool,
assignee: Assignee|null, state: TaskState, assigned_at, due_at,
completed_by: Assignee|null, completed_at, note, evidence_file_id,
check_result: {ok: bool, reason: str, ...}|null, return_reason, attempts,
robot: {key, display_name_ar}|null, can_run_robot: bool          -- P2.2
```
- `robot` / `can_run_robot`: for `robot` steps, the robot definition behind the
  "تشغيل الروبوت" button, and whether **the caller** may press it (the caller is the robot
  operator of the definition's portal account, holds `robots:run`, and the task is open). `null` / `false`
  for other step types. Until P2.2 they are `null` / `false`.
- `check_result`: the last `agent_check` verdict on this task (`ok` and an Arabic `reason`
  at least), or `null`.
- `attempts`: number of submissions that `agent_check` evaluated on **this same task**;
  a rejection does not create a new task row. After 2 rejections the task is `escalated`.

**CaseItem**
```text
id, ref, asset_id, asset_kind: AssetKind, asset_number, branch_id, branch_code, branch_name,
region_code, template_id, template_kind, state: CaseState, opened_at, closed_at,
expiry_date, days_left, current_step: CurrentStep|null
```

## Endpoints — read (for the dashboard and case screens)

### `GET /asset-kinds` — P2.2 · `assets:read`
Every asset kind, adapters first and `other` last:
`[{ key, label_ar, portal: str|null, template_kind: str|null }]`. `portal` is the Portal
Adapter; `null` means the kind is tracked (expiry alerts, imports) without a portal or
renewal cases yet. Use it for kind filters and labels instead of a hard-coded list.

### `GET /assets` — P2.1 · `assets:read`
The `assets` resource confirmed for the web (`/licenses` stays for Streamlit until it is
removed). Filters (AND): `kind` (AssetKind), `branch_code`, `region` (region code),
`status`, `expires_within` (days, e.g. `90`), `expired` (bool), `expires_from` /
`expires_to` (dates, inclusive; from after to is 422), `q` (number or branch name, contains),
plus `limit`/`offset`. Order (contract): `expiry_date` ascending, then `id` ascending.
Header: `X-Total-Count`.

Item:
```text
id, kind: AssetKind, number, branch_id, branch_code, branch_name, region_code,
issue_date, expiry_date, days_left, status, open_case_id: int|null
```

### `GET /dashboard/summary` — P2.1 · `assets:read`
KPIs over the caller's scope (one request instead of counting client-side lists):
```text
assets_total, in_renewal_window (days_left ≤ 90, not expired), expired,
cases_active (open|in_progress|waiting_human|escalated), cases_by_state: {CaseState: int},
tasks_overdue, tasks_waiting_human (assigned|rejected|escalated), generated_at
```
P2.2 adds `robot_runs_running` and `robot_runs_queued`.

### `GET /cases` — P2.1 · `cases:read`
Filters (all optional, AND): `state` (CaseState, repeatable), `branch_code`, `region`
(region code), `asset_kind`, `assignee_id` (assignee of the current step), `overdue` (bool,
current step), plus `limit`/`offset`. Order: overdue first, then `days_left` ascending.
Header: `X-Total-Count`. Item: **CaseItem**.

### `GET /cases/{id}` — P2.1 · `cases:read`
CaseItem plus:
- `timeline[]`: **every step of the case's template, in `seq` order**:
  - executed steps (including `robot` and `agent_check`, with `assignee = null`): a full Task;
  - steps skipped by `skip_if`: `state = skipped`;
  - steps not reached yet: `state = upcoming` and **no `id`** (task-only fields are `null`).
- `documents[]`: `{ id, kind, filename, uploaded_at, uploaded_by: Assignee|null }`
  (empty until P2.5). Comments are not in P2.

`404` with an Arabic `detail` if the case does not exist in the tenant or the caller's scope.

### `GET /cases/{id}/robot-runs` — P2.2 · `cases:read`
Newest first:
```text
id, task_id, robot: {key, display_name_ar}, action, mode: "attended"|"unattended",
provider: "uipath"|"mock", portal_account, requested_by: Assignee|null,
status: RobotRunStatus, queue_position: int|null, ready_at, started_at, finished_at,
error_code, error (Arabic, or null), can_cancel: bool,
steps[]: { seq, name, status: RobotStepStatus, message, at,
           screenshot_url: str|null }
```
`can_cancel` (P2.3, asked by the web in #18): **the caller** may cancel the run now: it is
`queued`, `ready` or `running`, and the caller is the account's robot operator or holds
`robots:cancel_any`. Show the cancel button from it; it is on every robot-run item (case
runs, the account queue, diagnostics, the stream's `robot_run` event).
`screenshot_url` is a pre-signed S3 GET URL valid for 15 minutes (re-fetch the run to renew
it); `null` when the step has no screenshot.

### `GET /cases/{id}/agent-steps` — P2.3 (read API) · `cases:read`
Newest first, `limit`/`offset`, `X-Total-Count`; `404` outside the caller's scope:
```text
id, at, task_id, tool, summary, decision: AgentDecision, confidence (0..1)
```
- `tool`: short display label (e.g. `"فحص الاعتماديات"`, `"UiPath · بوابة بلدي"`).
- `summary`: one or two Arabic lines, ready to display. It is a summary of the reason, not
  the model's raw reasoning; prompts and full traces stay in Langfuse.
- `handoff_human`: the agent did not decide alone (confidence below `AGENT_MIN_CONFIDENCE`,
  the rules contradicted it, or it asked for a person), so a human task was created: the
  checked task itself is given to a person (`assignee` set, `state` = `assigned`, or
  `escalated` for a person's own submission or when nobody could be assigned) and its
  `check_result` is `{ok: false, reason, handoff: true, confidence}`; the case becomes
  `waiting_human`. `summary` is the reason.
- `retry`: the agent is waiting for the robot run it requested (or the model was
  unavailable); the task stays `checking`. Every model failure is one item; after
  `AGENT_LLM_OUTAGE_HOURS` (24) of failures the task is handed to the licensing manager
  with the reason `"خدمة الـ LLM غير متاحة…"`.
- Items not written by the agent: `tool` = `"قرار بشري"` (a person closed a hand-off) and
  `"حارس الروبوت"` (3 failed robot runs escalated the task).
- The agent writes one item per tool call (`info`) and one for the verdict (`tool` =
  `"قرار التحقق"`), each as it happens (P2.3 B).

### `GET /cases/{id}/events/stream` — P2.3 (read API) · `cases:read`
Server-Sent Events, `Content-Type: text/event-stream`. `404` (Arabic `detail`, same as a
missing case) when the case is outside the caller's branch scope.
- **Auth:** the bearer token in the `Authorization` header — the browser `EventSource`
  cannot send headers, so the web uses a fetch-based SSE client (e.g.
  `@microsoft/fetch-event-source`). No tokens in the URL.
- Each event: `id:` = `case_events.id`, `event:` = type, `data:` = JSON:

  | `event` | `data` |
  |---|---|
  | `agent_step` | an agent-steps item |
  | `robot_step` | `{ run_id, step: <robot step> }` |
  | `robot_run` | a robot-runs item without `steps` |
  | `task` | a Task (state change) |
  | `case` | `{ id, state, current_step }` |
- **Data is rendered when the event is sent**, in the shape of the matching REST item and
  for the reader (`can_run_robot` is the reader's own; `screenshot_url` is fresh). An event
  therefore shows the row's current state: apply events as upserts keyed by the item's id
  (agent step `id`, task `id`, run `id`, `run_id` + `step.seq`), not as a history log.
- **Without `Last-Event-ID` the case's whole history is sent first**, then new events, so a
  page can be built from the stream alone. Reconnect with `Last-Event-ID` (an integer ≥ 0,
  else **422**) to receive only the missed events. An event may arrive twice after a
  reconnect, or with an `id` lower than the previous one (an event committed late is still
  sent): both are harmless with upserts.
- A `: ping` comment every 15 s (`SSE_PING_SECONDS`) keeps proxies open.
- The server closes the stream when the case is closed or cancelled (the last event is the
  `case` event with that state: do not reconnect), and when the access token expires or
  after `SSE_MAX_SECONDS` (default 15 minutes): reconnect with a fresh token and
  `Last-Event-ID`.
- **Every event type is a schema in `openapi.json`**: the 200 response of this endpoint is
  `oneOf` `AgentStepStreamEvent`, `RobotStepStreamEvent`, `RobotRunStreamEvent`,
  `TaskStreamEvent`, `CaseStreamStateEvent`, discriminated by `event`; each is
  `{ id, event, data }` with `data` = `AgentStepOut`, `RobotStepEvent`, `RobotRunItem`,
  `TaskOut`, `CaseStateEvent`. They describe the SSE message's three fields together;
  generate the web types from these components.
- Written today by: case opening, robot runs and steps, the task change after a robot
  result, agent steps, agent checks (task and case state), and the step engine (P2.4: a
  step's new task, a rejected step handed to a person, the case closed). Human tasks (P2.5)
  add writers; the endpoint does not change.

## Endpoints — human tasks (P2.5; `GET /me/tasks` since P2.3)

### `GET /me/tasks` — P2.3 (read API) · `tasks:read`
Narrowed to the caller's branch scope: a task on a branch the caller's grant no longer
covers is not listed. `sla_ratio` is `null` without both `assigned_at` and `due_at`.
Until P2.5 assigns tasks, only seeded tasks are listed.
Open tasks assigned to the current user (`assigned`, `rejected`, `escalated`; `submitted`
and `checking` are shown as waiting for verification). Order: **overdue first**, then by
`due_at` ascending. `limit`/`offset`, `X-Total-Count`. Each item: Task fields plus
`case_id, case_ref, branch_code, branch_name, asset_kind, expiry_date, days_left, sla_ratio, sla_stage, overdue`.

### `POST /tasks/{id}/complete` · `tasks:complete`
Body (both optional): `{ "note": string|null (max 2000), "evidence_file_id": int|null }`.
- Only for `step_type = human`. Other step types → **409** (approvals use `/decide`).
- Task must be assigned to the caller (or the caller is `licensing_manager`/`admin` and the
  task is `escalated`) and in `assigned`/`rejected`/`escalated` → otherwise **409** (or
  **403** if not the assignee).
- Step `requires_evidence` and no `evidence_file_id` → **422**. The file must belong to the
  same case → otherwise **422**.
- Effect: stores `note`/`evidence_file_id`, sets `state = submitted`, wakes the case
  workflow (its task event goes through the outbox relay), and returns the updated Task.
  `agent_check` then moves it to `done` or back to `rejected` (with `return_reason`).
  The client sees the verdict on the event stream (or by refreshing).
- **A human step without a check strategy** (e.g. `pay_sadad`, verified by the next
  `agent_check` step; `nafath_approval`) becomes `done` at once (P2.5).
- The second rejection escalates the task (`escalated`, licensing manager emailed).

**Handed-off tasks (decided 2026-12-08; rules live in `app/services/handoff.py`
`close_handoff()`, P2.5 only adds the HTTP layer).** A task with `check_result.handoff =
true` in `assigned`/`escalated` is the human task of an agent hand-off (or of 3 failed
robot runs, or of an LLM outage). Its `step_type` is whatever the step is (`agent_check`,
`robot`, `human`), and this endpoint accepts it:
- caller = the assignee holding `tasks:complete`, or a holder of
  `tasks:complete_escalated` (`licensing_manager`, `admin`) on the branch when it is
  `escalated` → otherwise **403**; not a hand-off → **409**;
- **`note` is mandatory** (the reason of the decision, 1..2000 chars) → otherwise **422**;
- `evidence_file_id` is mandatory when the step `requires_evidence`, and must be a
  document of the same case → otherwise **422**;
- effect: `state = done` directly (no `agent_check` after it: the person decided instead of
  the agent), `completed_by`/`completed_at`, `check_result = {ok: true, reason: <note>,
  handoff: true, decided_by: "human", decided_by_user_id, decided_by_name}`; one
  agent-steps item (`tool` = `"قرار بشري"`, `decision` = `approved`, `summary` =
  `"قرار بشري بدل الـ Agent — <display name>: <note>"`, never the email) and one `audit_log` row
  (`task.human_decision`, actor = the person).

### `POST /tasks/{id}/decide` · `approvals:decide`
Body: `{ "decision": "approve"|"reject", "note": string|null }` (`note` required on reject → 422).
Only for `step_type = approval`, assigned to the caller (or, when `escalated`, a holder of
`approvals:decide` and `tasks:complete_escalated` on the branch), in `assigned`/`escalated`;
otherwise 409/403 as above. Always answered by a human (the agent has no approve tool).
Returns the updated Task.
- `approve` → `done`, `check_result = {ok: true, reason, decided_by: "human", …}`;
  `audit_log` `task.approve`.
- `reject` (owner, 2026-12-08) → an **escalated hand-off to the licensing manager** (else a
  tenant admin; with neither → **409**, nothing changes) with the
  reason (`check_result.handoff = true`, reason `"رفض الاعتماد — <name>: <note>"`), an
  agent-steps item (`tool` = `approval`, `decision` = `rejected`) and `audit_log`
  `task.reject`. The manager closes it with `POST /tasks/{id}/complete` (note mandatory, a
  human decision).

### `POST /task-links/resolve` · any signed-in user (P2.5)
Body `{ "token": string }`, the `token` query parameter of an email link
(`{WEB_BASE_URL}/tasks/open?token=…`, the "فتح المهمة" button; "تم التنفيذ" adds
`&action=complete`). The web app signs the user in as usual first. Returns
`{ task_id, case_id }`. The token is stored as SHA-256 only, is **bound to the email's
recipient** (someone else → **403**), works **once** and expires after `TASK_LINK_DAYS`
(default 7) → **410**; unknown → **404**.

### Task emails, reminders and escalation (P2.5, DESIGN §5)
Sent by the worker (`python cli.py worker`, Mailpit in development) from the
`notifications` outbox. Subject `[BW-CASE-000123] <kind>: <step> — <branch>`; body: branch,
license and expiry, days left, what is required (evidence), due date (Riyadh time), the
return reason, the two buttons. Who gets what:
| When | To |
|---|---|
| a person's task starts / a hand-off | the assignee (`assigned`, or `escalated`) |
| the agent returns the work | the assignee (`returned`), with a fresh SLA; the 2nd time the task moves to the licensing manager (`escalated`, both told) |
| 50% of the SLA | the assignee (`reminder`) |
| 100% | the assignee + their direct manager (the branch's regional manager, else the licensing manager) (`overdue`) |
| 150% | the task and the case become `escalated` and the task moves to the licensing manager (both told, `escalated`); agent-steps item `tool` = `sla` |
| the robot asks for Nafath (`login_nafath_requested`) | the account's Nafath owner (`nafath`): the task "موافقة نفاذ" (5 min SLA) opens at once; the robot's `success` on that step closes it |
The case workflow sleeps on a Temporal timer until the next SLA stage (`tasks.sla_stage`).

### `POST /documents` · `documents:create`
`multipart/form-data`: `file`, `case_id`, optional `kind` (`evidence` by default; one of
`evidence`, `lease_contract`, `payment_receipt`, `other` → otherwise **422**: robot file kinds
are written by the RPA Bridge only). **PDF, JPEG, PNG or WEBP, at most
10 MB** (checked on content, not only the declared type) → otherwise **413** / **415** with an
Arabic `detail`. Stores the file in S3 and returns
`{ id, case_id, kind, filename, content_type, size, uploaded_at }`.
`evidence_file_id` refers to this `id`.

## Endpoints — robot runs (P2.2, for the web)

Attended robots run on the user's PC (UiPath Assistant) and are started by the browser
with the UiPath Robot JavaScript SDK; see `docs/rpa/BALADY_ROBOT_CONTRACT.md` §1.

### `POST /tasks/{id}/robot-run` · `robots:run`
No body. Allowed when the task is a `robot` step, open, and `can_run_robot` is true for the
caller (otherwise **403**; task outside scope → **404**). One active run per task: if the
task already has a `queued`/`ready`/`running` run → **409** with that run's id in the
`X-Run-Id` response header.
- Portal account free → run `ready` (holds the account lock, start before `start_before`).
- Portal account busy → run `queued` with `queue_position`; the launch fields are `null`.
  When its turn comes it becomes `ready` and the requester is notified.
- On `ready`, the account's Nafath owner is notified that the robot is about to start.
- **The run's `action` may be `check_status` on a submit step**: after a `submit_renewal`
  run of unknown outcome (launched, not `done`), the platform starts the status check
  first. `submit_renewal` runs again only if the check failed with `REQUEST_NOT_FOUND`;
  if it found the request, the task is handed to the licensing manager (never re-submitted). Show the run's own `robot` /
  `action`, not the step's.
- After 3 failed runs (`failed`/`expired`) the task is escalated to the licensing manager
  (a hand-off, see `POST /tasks/{id}/complete`) and this endpoint answers **409** until
  that person closes it.

Response **201**:
```text
run_id, status: "ready"|"queued", queue_position: int|null, start_before: datetime|null,
launch: { provider: "uipath"|"mock", mode: "attended",
          process_name: "Balady_License", launch_token: str, heartbeat_seconds: int,
          input_arguments: { "in_BW_Input": "<JSON string, robot contract §3>" } } | null
```
With `provider = mock` the server runs the mock robot itself; the web only shows progress.
With `uipath`, the web calls `robot.getProcesses()`, finds `process_name`, and
`createJob(process.id, input_arguments)` + `startJob(job)`. If Robot JS reports
`missing-components` or the process is missing, the web shows an Arabic message and calls
`POST /robot-runs/{id}/cancel` to release the account.

The platform is served over HTTPS (Robot JS runs from the platform's page); only local
development uses `http://localhost`.

### `POST /robot-runs/{id}/launch` · `robots:run`
For the account's robot operator, on a run that is `ready` and that nobody launched yet (it
was `queued` and its turn came, its process is a robot console's, or a console's reservation
was released): returns the same body as above, with the run's tokens. Not `ready` → **409**.

**One live launch per process and account (since 2026-12-30).** A run that was launched
(its tokens are with a browser tab or a robot console) and is still `ready` or `running` is
never launched again: **409** with `code: run_already_live` and the live run's id in
`X-Run-Id`. The same answer for a `queued` run while the account's current run is a live
one of the same process. The first launch keeps its tokens. The platform decides this; a
lock in the browser only saves the request. Before this date a second launch of a launched
`ready` run was granted with new tokens, which let a second tab start the same process
beside the first. A launch that never reached its tab ends as `TAB_CLOSED` after
`RPA_HEARTBEAT_TIMEOUT_SECONDS` without a heartbeat (or the operator cancels it); the
task's next run then starts as usual.

### `POST /robot-runs/{id}/cancel` · `robots:read` + operator or `robots:cancel_any`
The account's robot operator (or a holder of `robots:cancel_any`: `licensing_manager`,
`admin`) cancels a `queued`, `ready` or `running` run → `cancelled`,
lock released, next queued run promoted. A finished run → **409**. Cancelling a `running`
run (since 2026-12-28) does not reach the robot by itself: later callbacks of that run are
refused (409) and never change it, a console that holds the run gets `stop_run: true` on its
next heartbeat, and after a cancelled `submit_renewal` the next run is `check_status`.

### `POST /robot-runs/{id}/heartbeat` · `robots:run`
Sent by the tab that launched the run every `heartbeat_seconds` (in the launch body) while
the run is `ready` (after launch) or `running`. **204**; run not active → **409** (the web
stops sending and shows the run's status). When the run is over, the 409 carries `code`
(`ErrorOut.code`, since 2026-12-28): `run_cancelled` (someone cancelled it, maybe from
another browser: the tab stops the robot it started), `run_completed` (the robot's own
normal finish: nothing to stop), `run_failed`, `run_expired`. A run that is not over
(`queued`, or `ready` and not launched) has no code. `X-Run-Id` is kept. 401 / 403 / 404
are unchanged and carry no code: only the account's robot operator learns why. No heartbeat for `RPA_HEARTBEAT_TIMEOUT_SECONDS`
→ the run is `failed` with `error_code = "TAB_CLOSED"` and the account lock is released.

### `POST /robot-runs/{id}/abandon` · no Keycloak token: the launch token in the body
`navigator.sendBeacon` from the launching tab on `pagehide`: the run is `failed` with
`TAB_CLOSED` at once (same effect as a missed heartbeat). **204**, idempotent. A beacon cannot
set an `Authorization` header, so this endpoint also accepts the run's launch token in the
body (`{ "token": "<launch token>" }`, from the launch body, stored as SHA-256). Send the
body as `text/plain` (a JSON string): a beacon with that type needs no CORS preflight.

### `GET /robots/diagnostics` · `robots:diagnose`
For the robot diagnostics page:
```text
accounts[]: { key, display_name_ar, nafath_owner: Assignee|null, robot_operator: Assignee|null,
              active: RobotRunItem|null, queued_count, last_run: RobotRunItem|null }
robots[]:   { key, display_name_ar, process_name, action, mode, provider, step_key,
              account_key, last_status: RobotRunStatus|null, last_error_code: str|null,
              last_robot_version: str|null, last_contract_version: str|null,
              contract_warning: str|null (Arabic: last result without / with another
              contract version) }
config:     { https: bool, callback_base_url, start_timeout_minutes, stale_minutes,
              heartbeat_seconds, heartbeat_timeout_seconds, contract_version: int }
recent_failures[]: RobotRunItem (last 10 failed/expired, with error_code and error)
```
The page also runs checks in the operator's browser and shows them next to the server
data: secure context (HTTPS), Robot JS loaded, `UiPathRobot.init()` connected (consent
given), and each robot definition's `process_name` present in `getProcesses()`.

### `GET /portal-accounts/{key}/queue` · `robots:read`
The account's current run and the waiting ones, in order:
`{ account: {key, display_name_ar}, active: RobotRunItem|null, queued: [RobotRunItem] }`
(the robot-runs item without `steps`, plus `case_ref` and `branch_code`).

## Endpoints — audit log (admin, `audit:read`, global grant only)

`GET /admin/audit-log?limit=100&cursor=<id>` → `[AuditEntry]`, newest first: `{id, actor,
action, entity, entity_id, before, after, at, outcome: "success"|"denied"|"failed",
request_id|null}`. `limit` 1–500. When older entries remain, the response header
**`X-Next-Cursor`** carries the `cursor` of the next page; no header = last page. The
actions and what writes them: `docs/AUDIT.md`. A signed-in user's 403 on any endpoint is an
entry too (`access.denied`, outcome `denied`).

## Endpoints — robot callbacks (P2.2, not for the web)

Called by the robot (UiPath or mock) during a Robot Run; specified in
`docs/rpa/BALADY_ROBOT_CONTRACT.md`. Auth: `Authorization: Bearer <run callback token>`
(one random token per run, stored as SHA-256; accepted only while the run is `ready` or
`running`, so it lives at most `RPA_START_TIMEOUT_MINUTES` before the first callback and then
until the run ends or goes stale (`RPA_STALE_MINUTES` without a callback); a launched
run is not launched again, so the token is never replaced while it is valid). A `done` result without the action's output keys fails the run with
`SYSTEM_ERROR`. Not Keycloak. The token reaches the robot through the browser that launched the
run (input argument); robot results are still verified by `agent_check`.

- `POST /rpa/runs/{run_id}/steps` — multipart: `meta` (JSON `{seq, name, status, message,
  data}`) + optional `screenshot` (PNG/JPEG ≤ 5 MB). Idempotent on `(run_id, seq, status)`.
- `POST /rpa/runs/{run_id}/files` — multipart: `kind` (`license_pdf`) + `file` (PDF ≤ 10 MB);
  returns `{file_id}` (a `documents` row of the run's case).
- `POST /rpa/runs/{run_id}/result` — JSON `{status: "done"|"failed", output: {...},
  error_code, error_message, contract_version, robot_version}`. Idempotent; a second
  different result → 409. `contract_version` (the robot's `out_ContractVersion`) other
  than `ROBOT_CONTRACT_VERSION` fails the run with `ROBOT_CONTRACT_MISMATCH` (output not
  stored, task to the licensing manager); missing is accepted for now (diagnostics warning).

## Endpoints — robot registry (admin, `robots:manage`, global grant only)

Admins add the UiPath Assistant robots from the screen; the Portal Adapters only seed the
defaults when missing. Every add or edit is in `audit_log` (`robot_definition.create` /
`robot_definition.update`). No delete. Refusals carry an Arabic `detail`.

- `GET /admin/robot-steps` → `[{template_kind, template_name_ar, step_key, step_name_ar,
  step_type: "robot"|"agent_check", account_key, action|null}]`: the steps a robot can
  serve (the dropdown).
- `GET /admin/robot-definitions` → `[RobotDefinitionOut]`: `{key, display_name_ar,
  process_name, action, step_key, account_key, mode, provider, is_active,
  last_robot_version, last_contract_version, contract_warning}`.
- `POST /admin/robot-definitions` `{key, display_name_ar, process_name, step_key,
  account_key, action?, mode: "attended", provider: "uipath"|"mock", is_active?}` → 201.
  422: unknown account, not a robot step of the account's portal template, invalid key;
  409: key taken, the same process already serves that action, another active robot on
  the step (deactivate it first).
- `PATCH /admin/robot-definitions/{key}` `{display_name_ar?, process_name?, is_active?}`
  → 200 (only the fields sent change; others → 422). 404 unknown key; 409 as above.

## Permissions added to `app/authz.py` (with tests)

| Resource:action | Roles |
|---|---|
| `cases:read` | all roles (scoped) |
| `tasks:read` (P2.3) | every role that can be assigned a human task or an approval: `licensing_manager`, `regional_manager`, `finance_approver`, `accountant`, `branch_officer`, `procurement` (and `admin`). Not `viewer`, not `robot_operator` |
| `tasks:complete` (P2.5) | the same roles |
| `approvals:decide` | `finance_approver`, `regional_manager`, `licensing_manager` |
| `documents:create` | `branch_officer`, `accountant`, `licensing_manager` |
| `robots:run` | `robot_operator` (new role, "مشغّل الروبوت"); the button and run actions also need the caller to be the portal account's `robot_operator_user_id` |
| `robots:read` | every role with `cases:read` |
| `robots:cancel_any` | `licensing_manager` (and `admin`): cancel any queued, ready or running run |
| `robots:diagnose` | `robot_operator`, `licensing_manager` (and `admin`): the diagnostics page shows people and setup |
| `robots:manage` | `admin` only, global grant: the robot registry (`/admin/robot-definitions`, `/admin/robot-steps`) |

`assets:read` (used by `GET /assets` and `GET /dashboard/summary`) already exists for every
role since P1. `admin` keeps `*:*`. Assignment still decides *which* task a user may complete.

## Schema additions this contract needs (DESIGN §9)

`tasks.assigned_at`, `tasks.note`; `documents.filename/content_type/size/uploaded_at`;
`portal_accounts`, `robot_definitions`, `robot_runs` (extended), `robot_run_steps`,
`agent_steps`, `case_events`;
`approvals.token_hash`.

## Web changes when switching from mocks (for OpenCode)

| `web/src/types/provisional.ts` | Contract |
|---|---|
| `CaseOut.number`, `TaskOut.case_number` | `ref`, `case_ref` |
| `CaseOut.current_step_name/_type`, `assignee_name` | `current_step.{name,type,assignee.name}` |
| `TaskOut.assignee_name` | `assignee.name` |
| `TaskOut.opened_at` | `assigned_at` |
| `TaskOut.sla_hours` | not sent; use `sla_ratio` (or `due_at − assigned_at`) |
| `TaskOut.evidence_name` | `evidence_file_id` + `documents[]` |
| `LicenseOut.type` (assets screen) | `GET /assets` item `kind` (+ `branch_name`) |
| `AgentDecision` | adds `handoff_human` |
| `RobotRun.status` `"done"/"running"/"failed"` | adds `queued`, `cancelled` |
| `RobotStep.screenshot` (caption) | `screenshot_url` (pre-signed, 15 min) |
| KPI counts from lists (`lib/kpi.ts`) | `GET /dashboard/summary` |
| mock `EventSource` in `use-agent-event-stream.ts` | fetch-based SSE with the bearer header |
| evidence limit 10 MB image/PDF | same (10 MB; PDF/JPEG/PNG/WEBP) |
