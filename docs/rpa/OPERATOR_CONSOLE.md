# Robot Operator Console (design)

Status: **design, not implemented** (owner request 2026-12-23). Branch
`docs/robot-operator-console`. One implementation PR per numbered part in §9.

The goal: when a stage finishes **with proof**, the next robot starts on the robot PC at once,
with no person clicking. The platform still decides who works next; a robot never calls
another robot; the batch API (`/api/v1/rpa/batch/{action}/check|work|results`,
`docs/rpa/MASAR_ROBOT_CONTRACT.md`) does not change.

Facts this design rests on (not re-decided here):
- UiPath Automation Cloud; the robots are **attended**. Orchestrator API jobs and time
  triggers cannot start an attended robot.
- Batch robots authenticate with a `bwr_` token (stored as SHA-256, `robot_clients`) that the
  process reads from an Orchestrator Credential asset; work is leased with
  `SELECT ... FOR UPDATE SKIP LOCKED` (`app/services/masar_work.py`); an expired lease returns
  the item and counts an attempt.
- Robot JS (`@uipath/robot`, pinned, `docs/DECISIONS.md` 2026-12-07) already starts the
  per-case Balady robot from a browser tab (`docs/rpa/BALADY_ROBOT_CONTRACT.md`, the
  "تشغيل الروبوت" button, `robot_operator` role).
- Stage order: `docs/features/renewal-stages-design.md`. Balady needs one Nafath approval per
  login.

## 1. Mechanism

**Decision: a console page served by the platform, open full-time on the robot PC. It
listens to a server-sent event stream "work is ready for action X" and starts the matching
UiPath process locally through Robot JS.**

| | Console + SSE + Robot JS (chosen) | (a) Polling loop inside a long-running attended process | (b) Unattended robots now |
|---|---|---|---|
| Start delay | seconds (event) | the poll interval (minutes) | seconds (Orchestrator job) |
| Works with attended licences | yes (Robot JS is made for it) | yes | no: needs Unattended licences and a robot account per machine |
| One process at a time | the console queues | the loop *is* the only process: every other process waits for it to stop | Orchestrator queues |
| Failure visibility | console heartbeat + start reports | a crashed loop is silent until someone looks | Orchestrator job status |
| Cost / change now | one page + 4 small endpoints | a new UiPath process, a token per loop, no new API | licences, machine setup, an Orchestrator client in the platform |
| Robot code | unchanged | rewrite every process as a sub-flow of the loop | unchanged |

Why it wins now: it is immediate, it keeps every existing process and the batch API as they
are, it reuses Robot JS which the platform already uses and vetted, and the failure modes
become platform alerts instead of silence. (a) is slower, hides crashes and blocks the PC;
(b) is the right end state but needs licences the owner has not bought.

**Migration to Unattended** (when licences exist):
- *Changes:* a platform-side **dispatcher** (a Temporal activity in `workflows/`) replaces
  the console. On the same "ready" signal it calls Orchestrator `StartJobs` for the process of
  the action (same allow-list, §6) with an OAuth client credential from env. Health comes
  from Orchestrator job states instead of the console heartbeat. The console page and its
  endpoints are retired (kept one release behind a setting).
- *Stays:* the batch API and its contract, `bwr_` tokens in the Credential asset, leases,
  results, verdicts, every UiPath process, the ready signal (§2), the audit actions, the
  Arabic alerts.

## 2. Flow

The **ready signal** is computed, never trusted from a writer: an action is ready for a
tenant when the same query `claim()` uses (`masar_work._candidates`, generalised per action)
finds at least one claimable item. Writers that make an item claimable (a stage done with
proof, a lease expiring, a person returning a task to the robot) call
`robot_ready.signal(session, tenant_id, action)` in their transaction; it inserts a
`robot_ready_events` row (ids and action only). The stream re-checks every
`RPA_CONSOLE_RECHECK_SECONDS` (default 60) as a safety net, so a missed signal costs one
minute, never a day.

```mermaid
sequenceDiagram
    autonumber
    participant P as Platform (services)
    participant S as GET /rpa/console/stream (SSE)
    participant C as Console page (robot PC)
    participant R as Robot JS + UiPath Assistant (localhost)
    participant U as UiPath process
    participant B as Batch API

    P->>P: stage done with proof (verdict recorded, commit)
    P->>P: next stage's task pending → robot_ready.signal(tenant, action)
    S-->>C: event "ready" {action, ready_count}
    C->>C: action in this console's allow-list? queue it (priority, §3)
    C->>P: POST /rpa/console/reserve {action} (atomic; 409 if none ready, running or paused)
    P-->>C: {run_id, process_name}
    C->>R: process(process_name).start()
    C->>P: POST /rpa/console/report {run_id, outcome: started, job_ref}
    R->>U: run (attended, operator's session)
    U->>B: GET /rpa/batch/{action}/check   (bwr_ token from Credential asset)
    U->>B: POST /rpa/batch/{action}/work   (lease)
    U->>B: POST /rpa/batch/{action}/results (proof per item)
    B->>P: verdicts → next stage ready → (back to 2)
    R-->>C: job finished / faulted
    C->>P: POST /rpa/console/report {outcome: finished | failed}
```

## 3. Concurrency

- **One process at a time per robot PC.** The console holds a local state `idle | starting |
  running | blocked`; it starts nothing unless `idle`. Robot JS reports the job's end. A job
  with no end after `RPA_CONSOLE_MAX_RUN_MINUTES` (default 120) is **stopped** through Robot
  JS and the console waits for the stop to be confirmed before it reports `failed`
  (`RUN_TIMEOUT`) and goes `idle`. If the stop cannot be confirmed, the console goes
  `blocked`, reports `RUN_STUCK` (alert «عملية الروبوت {process} لا تستجيب؛ أوقفها من
  UiPath Assistant ثم اضغط متابعة») and starts nothing until the operator confirms on the
  console.
- **Queue with priority.** Ready actions wait in a de-duplicated queue (an action is queued
  once, whatever the number of events). Order: stages nearest the end of a case first
  (close, download, track, verify, SADAD, fees, attach, documents, the Balady session, Masar
  reply, Masar request), then the oldest ready signal. Finishing cases in flight beats
  opening new ones.
- **Reserve before starting (atomic).** Right before a start the console calls `POST
  /rpa/console/reserve {action}`. In one transaction the platform checks that the action has
  claimable work, is not paused (§4) and has no live run in the tenant, and inserts a
  `robot_console_runs` row `reserved`; a partial unique index on (tenant_id, action) where
  state in (`reserved`, `started`) makes a second reservation fail with 409, whichever
  console asks. No work, paused or already running: 409 with the reason, the action leaves
  the queue, nothing is started. The answer carries the run id and the process name to start
  (§6). The console then starts and reports `started` (or `failed_to_start`, which frees the
  action). A process that still finds nothing at `/work` ends at once (empty claim).
- **Server-side recovery.** The console can disappear (tab closed, PC off) without reporting.
  The step engine frees an action on its own: a `reserved` run not `started` within 2 minutes
  becomes `failed` (`START_LOST`); a `started` run whose console has sent no heartbeat for
  3 × interval becomes `lost` (alert `CONSOLE_OFFLINE`). A `lost` run blocks nothing new on
  that console until it comes back and reports the job's real state (Robot JS job status).
  **Late reports:** a `finished` or `failed` report is terminal whatever the run's state: it
  is applied as is and frees the action. Only a `started` report or a heartbeat naming the run
  revives a `failed` or `lost` run to `started`, and only if the action is still free; if another run holds the action
  now, the answer is 409 and the console stops that job through Robot JS (its claim is
  released by its own lease). A heartbeat with **no** `run_id` (the console is idle) while
  the platform still holds a `started` run for that console ends that run `failed`
  (`REPORT_LOST`): a lost terminal report never keeps the action blocked. The heartbeat
  carries the console's live `run_id`, so a lost
  `started` report is repaired by the next heartbeat within 2 minutes, before `START_LOST`;
  other consoles may reserve the action again, and the leases keep any items still held by
  the old job (`SKIP LOCKED` gives a new job only free items).

## 4. Balady session batching (one Nafath per login)

All Balady stages that need a logged-in Balady session (submit, documents, attach, fees,
track, download, close) run in **one process per session**, action `balady_session`,
which claims every ready Balady item of the tenant in one `/work` call.

- **Collection window:** when `balady_session` becomes ready, the console does not start it
  at once. It waits until the first of: `RPA_BALADY_BATCH_WINDOW_MINUTES` (default 10) after
  the first ready signal, `ready_count >= RPA_BALADY_BATCH_MAX` (default 25), or the daily
  cut-off `RPA_BALADY_CUTOFF` (default 13:00 Riyadh), after which nothing new waits.
  Masar stages do not wait (no Nafath).
- **Max batch:** enforced by the server: `/work` for `balady_session` caps `limit` at
  `RPA_BALADY_BATCH_MAX` whatever the process sends (additive: the response already says how
  many items it gives). The rest waits for the next session (the ready signal stays on).
- **Nafath pending:** the process reports it with its own `bwr_` token on a new additive
  batch route `POST /rpa/batch/{action}/status {claim_id, state: waiting_nafath,
  nafath_number}` (the claim ties it to the tenant and the console run; no per-run callback
  token needed). The platform shows, to the
  `robot_operator` of the account and the licensing manager only, a banner on the dashboard
  and the console: «بانتظار موافقة نفاذ لتسجيل الدخول إلى بلدي، الرقم: NN. افتح تطبيق نفاذ
  ووافق خلال دقيقتين». No approval within `RPA_NAFATH_WAIT_MINUTES` (default 3): the
  process calls the new additive `POST /rpa/batch/{action}/release {claim_id, reason: NAFATH_TIMEOUT}`, which, in one
  transaction, writes the tenant pause below and frees
  every item of the claim at once **without** counting an attempt (Balady was never
  touched), and ends `failed` (`NAFATH_TIMEOUT`). An alert «لم تتم الموافقة على نفاذ؛ لم
  يبدأ تجديد الرخص الجاهزة» goes to the operator, and `balady_session` is **paused for the
  whole tenant** (`/reserve` answers 409 «موقوف بانتظار المشغّل» on every console) until the
  operator presses «إعادة المحاولة» (`POST /rpa/console/resume {action}`, `robots:run`,
  audited).

## 5. Health

- **Heartbeat:** the console sends `POST /rpa/console/heartbeat` every
  `RPA_CONSOLE_HEARTBEAT_SECONDS` (default 30) with `{assistant: ok|missing, state,
  run_id, running_action}` (`run_id` null when idle). Robot JS `init()` failing = `assistant: missing`.
- **Alerts** (existing `alerts` table, Arabic, to the robot operator and licensing manager;
  checked by the step engine beside the SLA checks, no new scheduler):

  | Condition | Code | Arabic message |
  |---|---|---|
  | no heartbeat for 3 × interval while ready work exists | `CONSOLE_OFFLINE` | «جهاز الروبوت غير متصل منذ {minutes} دقيقة، وهناك أعمال جاهزة» |
  | heartbeat says `assistant: missing` | `ASSISTANT_NOT_RUNNING` | «برنامج UiPath Assistant لا يعمل على جهاز الروبوت؛ شغّله ليبدأ العمل» |
  | report `failed_to_start` | `PROCESS_START_FAILED` | «تعذّر تشغيل عملية الروبوت {process}؛ تحقّق من تثبيتها على الجهاز» |
  | report `failed` / `RUN_TIMEOUT` | `PROCESS_FAILED` | «توقفت عملية الروبوت {process} قبل أن تنتهي» |

  One open alert per (console, code); it closes itself when the condition clears.
- **Leased work:** a dead console or process leaves its items leased; lease expiry returns
  them and counts an attempt; after `MAX_ATTEMPTS` (3) they go to a person. Today that rule
  is written for the Masar actions only (`masar_work`); part 1 makes it the rule of **every**
  batch action, `balady_session` included (attempt count, hand-off to the licensing manager,
  tests per action), so a Balady item whose process keeps dying is escalated, not retried
  forever.

## 6. Security

- **Identity:** a dedicated user per robot PC with the new role `robot_console` (no other
  role), signing in through Keycloak like any user (identity only). It holds only
  `rpa_console:listen` and `rpa_console:report`. The console row (`robot_consoles`) binds that
  user to one tenant and a closed list of actions; every route guarded by `rpa_console:*`
  resolves the console from the principal and **never** from the request. It cannot read
  cases, assets, tasks, users or files. The two routes for people are not console routes:
  `POST /resume` takes an operator (`robots:run`) and `/admin/robot-consoles` an admin
  (`robots:manage`); both take the tenant from the principal and the console or action from
  the request, checked against that tenant (another tenant's: 404).
- **Events carry no personal data:** `{action, ready_count}` and, for runs, ids. No branch,
  licence or CR number, no names. Nafath's number is shown only on the authenticated
  console and dashboard for that tenant, never in the stream's generic events.
- **No `bwr_` token in the browser:** the page never sees one. Processes keep reading their
  token from the Orchestrator Credential asset. The console's own session is a normal
  Keycloak session (short-lived access token in memory).
- **Robot JS only on the robot PC:** it talks to the local Assistant on localhost; the
  console page refuses to run anywhere Robot JS `init()` fails (shows «هذه الصفحة تعمل على
  جهاز الروبوت فقط»).
- **Allow-list:** the action → UiPath process name map is server configuration
  (`robot_consoles.processes`, set by an admin with `robots:manage`, audited). The page
  loads it from `GET /rpa/console/config` and reloads it on the stream's `config_changed`
  event; the name actually started is the one `/reserve` returns at that moment, so a change
  applies to the next start even if the page missed the event. An event names an action
  only; the console starts a process only if the action is in its allow-list and the process
  name comes from the server map. **An event's payload is data:** the console never runs, opens or evaluates
  anything named in it; an unknown action is ignored and reported (`UNKNOWN_ACTION`).
  The process gets **one** argument: the `run_id` from `/reserve` (an id, not a secret). It
  sends it as the optional, additive `console_run_id` of `/work`; the platform stores it on
  the claim, so `/status` and `/release` (which name a `claim_id`) are tied to that run: a
  status for a claim of another run, a run of another tenant or a run no longer live is
  refused (404) and audited. No other argument, and nothing from an event, reaches the
  process.
- **Tenant isolation:** `robot_consoles`, `robot_console_runs` and `robot_ready_events` are
  `TenantScoped`; the stream and `/ready` filter by the console's tenant and actions; another
  tenant's console id is 404.
- **Audit:** every start, finish, failure, refused start and config change is an
  `audit_log` row (`robot_console.started|finished|failed|refused|config_changed`), in the
  same transaction as the report.
- **Rate limits:** heartbeat and report under `RATE_LIMIT_ROBOT_CALLBACK`; the stream one
  connection per console (a second one closes the first).

## 7. API, authz and migration (for the implementation PRs)

All under `/api/v1/rpa/console`, additive; the batch API is unchanged.

| Route | Guard | Request → Response |
|---|---|---|
| `GET /config` | `rpa_console:listen` | → `{console_key, actions: [..], processes: {action: process_name}, heartbeat_seconds, batch: {window_minutes, max, cutoff}}` |
| `GET /stream` (SSE) | `rpa_console:listen` | events `ready {action, ready_count}`, `nafath {run_id, number}`, `ping` |
| `GET /ready?action=` | `rpa_console:listen` | → `{action, ready_count, running, paused}`; action outside the console's list: 404 |
| `POST /reserve` | `rpa_console:report` | `{action}` → `{run_id, process_name}`; 409 no work / running / paused |
| `POST /resume` | `robots:run` (the operator, not the console) | `{action}` → 204; lifts the tenant pause |
| `POST /heartbeat` | `rpa_console:report` | `{assistant, state, run_id, running_action}` → 204 |
| `POST /report` | `rpa_console:report` | `{run_id, outcome: started\|finished\|failed\|failed_to_start\|refused, job_ref?, code?}` → 204 |
| `GET/POST/PUT /admin/robot-consoles[/{id}]` | `robots:manage` | admin CRUD of consoles, actions and the process map |

`app/authz.py` POLICY: `("robot_console", "rpa_console", "listen")`, `("robot_console",
"rpa_console", "report")`; role label «جهاز الروبوت». Admins keep `robots:manage`.

Batch API, additive only (existing routes and bodies unchanged): `POST
/rpa/batch/{action}/status {claim_id, state, nafath_number?}` → 204, and `POST
/rpa/batch/{action}/release {claim_id, reason}` (`NAFATH_TIMEOUT` also writes the tenant pause, same transaction) → `{released}`; both with the `bwr_` token and its
action guard; `/work` caps `limit` per action.

Batch actions: `BATCH_ACTIONS` grows by `balady_session` (and the later stage actions as
their robots land); additive to the contract's enum.

Migration (one, next free number): tables `robot_consoles` (tenant_id, key, display_name_ar,
user_id, actions JSON, processes JSON, last_seen_at, assistant_ok, state, is_active),
`robot_console_runs` (tenant_id, console_id, action, state `reserved|started|finished|failed|lost`,
job_ref, code, reserved_at, started_at, ended_at; partial unique index (tenant_id, action)
where state in (`reserved`, `started`)), `robot_action_pauses` (tenant_id, action, reason,
paused_at, resumed_by), `robot_ready_events` (tenant_id, action, created_at; pruned after 7 days).
Downgrade drops them.

Settings (`.env.example`): `RPA_CONSOLE_RECHECK_SECONDS`, `RPA_CONSOLE_HEARTBEAT_SECONDS`,
`RPA_CONSOLE_MAX_RUN_MINUTES`, `RPA_BALADY_BATCH_WINDOW_MINUTES`, `RPA_BALADY_BATCH_MAX`,
`RPA_BALADY_CUTOFF`, `RPA_NAFATH_WAIT_MINUTES`.

**Test plan**
- Unit (SQLite): ready computed from claimable items only; signal on verdict, lease expiry,
  return to robot; `/ready` `running` while a run is `started`; alerts open and close per
  rule; Balady window/max/cut-off decisions (pure function in `app/rules.py`, `today`
  injected).
- Authz (rule 12): every console route × every role: only `robot_console` (and admin on
  `/admin`) passes; no token 401; another tenant's console or action 404; an action outside
  the console's list 404; the stream never sends another tenant's or another action's event.
- No-PII test: every event and response body checked against licence/CR/name fields.
- Integration (Postgres, `integration` marker): two consoles reserve one action at the same
  time → one 201, one 409; a reservation never started and a console without heartbeat are
  freed by the engine; `SKIP LOCKED` still splits work; `release` frees a claim without an
  attempt; the pause holds on every console until `resume`.
- Console logic (frontend PR) with a **mock Robot JS**: allow-list refusal, unknown action,
  one process at a time, queue priority, `init()` failure → `assistant: missing`, start
  failure → `failed_to_start` report.
- The mock batch robot (`orchestrator/`) drives a full case: stage done → ready → console
  (mock) → process (mock) → results → next stage.

Parts (one PR each, in order): (1) ready signal + `/ready` + `/reserve` + the server-side
recovery of runs (`START_LOST`, `lost`, late reports) + the lease rule for every batch
action + migration; (2) stream, config, heartbeat, report, alerts, audit, batch `/status`
and `/release`, `console_run_id`; (3) admin console CRUD; (4) frontend console page
(`web/`, request to the frontend owner); (5) `balady_session` action and batching.

## 8. Open questions for the owner (answered in §10)

1. **Collection window for Balady:** 10 minutes, max 25, cut-off 13:00? *Recommended: yes;
   adjustable per tenant later.*
2. **One robot PC or several?** *Recommended: design for several (it costs nothing), run
   one for the pilot.*
3. **Who approves Nafath:** the robot operator's phone? *Recommended: the robot operator
   (one fixed person per account), with the licensing manager as backup who sees the same
   banner.*
4. **Console sign-in:** a Keycloak user per PC with a long session, re-login weekly?
   *Recommended: yes; Keycloak "remember me" off, refresh token 7 days, alert when it
   expires.*
5. **Priority order** (§3, end-of-case stages first): *Recommended: keep it; an admin
   setting only if a real case needs another order.*

## 9. Not verified here

- Robot JS's exact API for job end and for listing installed processes on the pinned
  version (checked at implementation with Context7 and the package's own docs).
- That UiPath Assistant accepts a Robot JS start while the operator's screen is locked
  (attended robots usually need an unlocked session): to test on the robot PC in part 4.
- The Nafath step's exact screen and timing on Balady (from the robot team).

## 10. Owner answers (Mohamed, 2026-12-23)

These answers override any text above that disagrees with them.

| # | Question | Answer |
|---|---|---|
| 1 | Balady window | Approved: 10 minutes, 25 licences, cut-off 13:00 Riyadh. |
| 2 | Robot PCs | Design for several PCs; start with one. |
| 3 | Nafath approval | Only the identity holder logged in to Balady approves (Nafath goes to that person's phone). **No backup approver.** No answer in time: the batch is **postponed to the next day** and the licensing manager gets an alert. |
| 4 | Console sign-in | A Keycloak user per PC, refresh valid 7 days, provided its permissions are `rpa_console:listen` and `rpa_console:report` only. `/admin/robot-consoles` gets a «إلغاء الجهاز» button that ends the session at once. |
| 5 | Priority order | Approved (end-of-case stages first). |

What changes in the design because of the answers:
- §4 Nafath: the banner and the approval belong to the identity holder of the Balady
  account only; the licensing manager is told, not asked to approve. On `NAFATH_TIMEOUT`
  the `balady_session` pause lasts **until the next day** (it lifts itself at 00:00 Riyadh;
  «إعادة المحاولة» stays available to the operator the same day), and the alert goes to the
  licensing manager: «لم يوافق صاحب الهوية على نفاذ في الوقت؛ أُجّلت دفعة تجديد بلدي إلى
  الغد».
- §6 and §7, «إلغاء الجهاز»: `POST /admin/robot-consoles/{id}/revoke` (`robots:manage`,
  audited) sets the console inactive and ends its Keycloak sessions at once (Keycloak admin
  API: logout of the console user); every `rpa_console:*` route refuses an inactive console
  (401), and the open stream is closed. Test: after revoke, the stream, `/reserve`,
  `/report` and `/heartbeat` all refuse.
- Authz test (rule 12): the console user holds exactly `rpa_console:listen` and
  `rpa_console:report`; a test fails if the role gains any other permission.

Notes:
- **Implementation does not start before the stages design PR (`docs/renewal-stages-design`)
  is merged.** Its first step: match the stage and action names of this document with
  that one.
- Robot JS (job end, the process list on the pinned version), the Assistant with the screen
  locked, and the shape of the Nafath step on Balady are **tried on the robot PC during the
  pilot** before anything is built on them (§9).
