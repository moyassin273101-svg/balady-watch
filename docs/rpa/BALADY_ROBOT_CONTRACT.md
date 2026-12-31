# Balady robot contract — `Balady_License` (UiPath REFramework)

> العقد بين المنصة (RPA Bridge، `orchestrator/`) وروبوت `Balady_License`، وخطوات تعديل
> مشروع الـ REFramework في UiPath Studio خطوة بخطوة. الـ Mock Robot في المنصة بيطبّق نفس
> العقد بالظبط، فأي تغيير هنا لازم يتعمل في الاتنين.

- **Status:** v2 (2026-12-07): the owner's answers applied — **attended** robots started
  from the browser with the UiPath **Robot JavaScript SDK**, one Balady account with a run
  lock and a visible queue, no pledges on the renewal form. Platform side lands in P2.2
  `feat/backend-rpa-bridge`.
- **Design:** `docs/DESIGN.md` §3 (Balady template steps 3, 4, 7, 8, 9), §7 (RPA Bridge), §10.
  Decision and Robot JS research: `docs/DECISIONS.md` (2026-12-07).
- **API side:** `docs/API_CONTRACT_P2.md` → "Robot runs" and "Robot callbacks".
- **Contract version: 3** (`ROBOT_CONTRACT_VERSION` in `orchestrator/contract.py`). See §0.

## 0. Versions

- The contract has one integer version, `ROBOT_CONTRACT_VERSION` in
  `orchestrator/contract.py` (now **3**). **Any change to the robot's arguments** (an input
  key of §3, an output key of §4, an `out_*` argument, an error code the robot sends)
  **bumps it**, in the same PR as this document, the mock robot and
  `tests/test_robots.py`. Version history: 2 = attended robots (2026-12-07); 3 =
  `out_ContractVersion` / `out_RobotVersion` (2026-12-08).
- **Reserved actions (owner, 2026-12-14):** `lift_suspension` and `reissue_license` are in
  §2 and §4 but **no robot implements them yet**. They do not change an argument of the
  existing actions, so the version stays **3**; the bump ships with the first robot PR for
  them. Until then the platform never sends them unless an admin links a robot to those
  steps, and the case's person step carries the work.
- **Reserved actions of renewal v5 (owner, 2026-12-23,
  `docs/features/renewal-stages-design.md` §7):** `read_nafath_status` and
  `attach_documents` (§2, §4, steps 85 and 88, error `PORTAL_REFUSED_FILE`) are reserved
  the same way: no robot implements them yet, no argument of an existing action changes,
  the version stays **3**. Their robot definitions are seeded **inactive**; a tenant cannot
  switch to v5 before an admin activates them. The input of `attach_documents` (the two
  files to attach) is not defined yet: it comes with the first robot PR and the bump.
- The platform sends its version in the input (`contract_version`, §3). The robot checks it
  (`INVALID_INPUT` on another major) and **echoes the version it implements** as
  `out_ContractVersion`, with its own version as `out_RobotVersion` (the version of the
  published package, *Project → Settings*), in every result (§4, §5.3).
- **Mismatch:** a result whose `contract_version` differs from the platform's fails the run
  with `ROBOT_CONTRACT_MISMATCH` and a clear Arabic message. The output is **not stored**, so
  neither the Renewal Agent nor a guard acts on it, and the task goes to the licensing
  manager at once (no retry: only updating the robot or the platform helps).
- **Not sent** (robots built before version 3): the result is accepted as before, and the
  robot diagnostics page and `GET /admin/robot-definitions` show a warning on that robot.
  Once every robot sends it, the platform will refuse results without it (owner decision,
  2026-12-08).
- `robot_runs.robot_version` / `contract_version` keep what each run reported; the
  diagnostics page and the admin robot list show the robot version that ran last.

## 1. How a Robot Run flows (attended, P2)

```
Robot operator on the case page (task of type robot) ─► button "تشغيل الروبوت"
   (shown only to the portal account's one robot operator, see "The robot operator" below)
        │ POST /tasks/{id}/robot-run
        ▼
RPA Bridge: create robot_runs row for the robot definition
   ├─ portal account busy (another run ready/running on balady_main)
   │     ─► status queued, queue position shown in the UI; when it is this run's turn
   │        it becomes ready and the requester is told to start it
   └─ account free ─► status ready (holds the account lock) + one-time callback token
        │ response: process name + input arguments (incl. the token)
        │ Nafath owner of the account is notified: "الروبوت هيبدأ — جهّز تطبيق نفاذ"
        ▼
Browser (Robot JS SDK, HTTPS page) ─► local UiPath Robot (Assistant) runs Balady_License
        │ while ready/running after launch, the tab sends POST /robot-runs/{id}/heartbeat
        │ (tab closed ─► run failed TAB_CLOSED, lock released, see below)
        │ every milestone: POST /rpa/runs/{run_id}/steps  (+ screenshot)
        │ files (new license PDF): POST /rpa/runs/{run_id}/files
        └ end: POST /rpa/runs/{run_id}/result
RPA Bridge ─► robot_run_steps / case_events (live panel), releases the lock,
              promotes the next queued run ─► Temporal resumes the case
```

- **The robot operator.** Each portal account has exactly one robot operator
  (`portal_accounts.robot_operator_user_id`, admin setting, audited): the user whose PC has
  UiPath Assistant and the Robot JS add-on. Only that user sees "تشغيل الروبوت" and can
  start or launch runs on the account (a launched run is never launched a second time); the user must also hold the
  `robot_operator` role (`robots:run`). Others see the run status and the queue only.
- **HTTPS.** The platform (web and API, and so `RPA_CALLBACK_BASE_URL`) is served over HTTPS
  everywhere except local development on `localhost`/`127.0.0.1`. The API refuses to start
  with `APP_ENV=production` and an `http://` web origin or callback URL.
- **Tab closed = run failed.** From launch until the run ends, the launching tab sends
  `POST /robot-runs/{id}/heartbeat` every `RPA_HEARTBEAT_SECONDS` (default 15) and a
  `navigator.sendBeacon` to `POST /robot-runs/{id}/abandon` on `pagehide`. A beacon, or no
  heartbeat for `RPA_HEARTBEAT_TIMEOUT_SECONDS` (default 60), fails the run with
  `TAB_CLOSED`, releases the `balady_main` lock and promotes the next queued run. Later
  callbacks on that run are refused (its token is revoked) and logged. The robot may still
  be running on the PC (Robot JS does not document what closing the tab does), so the case
  is not retried blindly: the agent's next robot step is `check_status` before any new
  `submit_renewal`.
- **Cancelled while running (2026-12-28).** `POST /robot-runs/{id}/cancel` also takes a
  `running` run: it is `cancelled`, the lock is released and the next queued run promoted.
  The platform does not reach the robot: its later callbacks get **409** and change nothing
  (stop on a 409, do not retry), and a console that holds the run is told to stop it by its
  heartbeat (`stop_run`). As after a closed tab, the next robot step is `check_status`
  before any new `submit_renewal`. The lock is released at once, not when the process
  ends (decision 2026-12-28, `docs/DECISIONS.md`): the cancelled robot may still be on the
  portal for a short time.
- **Robot diagnostics page.** `GET /robots/diagnostics` (server side) plus checks the web
  runs in the operator's browser; see the API contract.
- **One run = one transaction.** In attended mode the input comes from the process input
  argument `in_BW_Input`, not from a queue (Step 4).
- **The account lock:** at most one run in `ready` or `running` per portal account
  (enforced by a partial unique index). A `ready` run that is not started within
  `RPA_START_TIMEOUT_MINUTES` (default 10) expires; a `running` run with no callback for
  `RPA_STALE_MINUTES` (default 30) is failed with `LOCK_TIMEOUT`. Both release the lock.
- **No blind re-submission (enforced by the platform since 2026-12-08).** After a
  `submit_renewal` run that was launched and did not end `done` (`TAB_CLOSED`, a timeout,
  any error), the next run of that step is `check_status`, whoever asks for it; it carries
  an empty `request_number` when no submission ever returned one. Only a status
  check that failed with `REQUEST_NOT_FOUND` (nothing was submitted) allows `submit_renewal`
  again. A status check that ends `done` found the request: the platform does not submit
  again and hands the step to the licensing manager with the request number.
- **Three failed runs of one task** (`failed` or `expired`) escalate the task to the
  licensing manager; no further run starts until that person decides.
- **Retries are the platform's decision** (agent `retry` → a new run, usually
  `check_status` first). The robot never retries a submission by itself: a blind retry of
  `submit_renewal` could submit a second application.
- **Later (not a P2 priority): unattended mode.** A robot definition with
  `mode = unattended` is started by the Bridge through an Orchestrator queue
  (`AddQueueItem`, queue `BW_Balady_Renewal`, *Auto retry = No*, unique reference
  `BW-RUN-<run_id>`) with the same input keys as `SpecificContent` and the same callbacks.
  Step 4 keeps both paths in the robot, so nothing changes in the actions.

## 2. Actions

| `action` | DESIGN §3 step | What the robot does | Stops before |
|---|---|---|---|
| `submit_renewal` | 3 (+ 4 Nafath) | log in, open the license, check for an existing request, fill and submit the renewal request, read the SADAD bill | **payment** |
| `check_status` | 8 | log in, open the request, read its status and notes | any change |
| `verify_payment` | 7 | log in, open the request/bill, read whether the bill is paid | any change |
| `download_license` | 9 | log in, download the issued license PDF, read the new expiry date | any change |
| `lift_suspension` | (suspended license) | **not implemented by the robot yet**: log in, open the suspended license, submit the request to lift the suspension | payment |
| `reissue_license` | (cancelled license) | **not implemented by the robot yet**: log in, submit the request to issue the license again | payment |
| `read_nafath_status` | v5 stage 4 | **not implemented by the robot yet**: log in, open the request, read whether its Nafath approval was received | any change |
| `attach_documents` | v5 stage 6 | **not implemented by the robot yet**: log in, open the request, attach the lease contract and the Civil Defense certificate | payment |

**Safety (DESIGN §10):** the robot never pays, never deletes or cancels anything on the
portal. The renewal form has **no pledges**, so the robot never ticks a terms/pledge
checkbox: any terms dialog, pledge, or payment screen it meets → `BusinessRuleException`
`UNEXPECTED_TERMS` with a screenshot (the portal changed; a human looks).

## 3. Input — `in_BW_Input` (JSON string)

The platform returns it from `POST /tasks/{id}/robot-run`; the browser passes it unchanged
as the process input argument **`in_BW_Input`** (String). In unattended mode the same keys
are the queue item's `SpecificContent`.

| Key | Example | Notes |
|---|---|---|
| `contract_version` | `"3"` | `ROBOT_CONTRACT_VERSION` (§0); robot rejects an unknown major version (`INVALID_INPUT`) |
| `run_id` | `"481"` | `robot_runs.id` |
| `case_ref` | `"BW-CASE-000123"` | for logs only |
| `action` | `"submit_renewal"` | one of §2 |
| `branch_code` | `"RYD-001"` | |
| `license_number` | `"4105123456"` | Balady license number (`assets.number`) |
| `cr_number` | `"1010123456"` | commercial register of the branch, if the form needs it; may be empty |
| `request_number` | `""` | Balady request number from an earlier `submit_renewal` (required for `verify_payment`, `download_license`; for `check_status` see below) |
| `portal_account` | `"balady_main"` | `portal_accounts.key`; the robot reads Orchestrator credential asset `BW_Portal_balady_main` |
| `callback_base_url` | `"http://127.0.0.1:8000"` | platform API base; empty = do not call back (offline testing) |
| `callback_token` | (random, 43 chars) | Bearer token for this run only |

No passwords, national IDs or personal data in the input: credentials stay in Orchestrator
assets. The callback token passes through the browser of the user who started the run
(see the DECISIONS trade-off): it is valid for this run only, only while the run is
`ready`/`running`, and stored as SHA-256 in the platform; every robot result is still
verified by an `agent_check` before the case moves on.

## 4. Output

Sent in the result callback. Also set as the process output argument **`out_BW_Output`**
(String, JSON, same keys) for logs and for unattended mode (queue item `Output`).
All values are strings:

| `action` | Output keys |
|---|---|
| `submit_renewal` | `request_number`, `already_submitted` (`"true"`/`"false"`), `sadad_bill_number`, `fee_amount` (SAR, decimal string), `portal_status` |
| `check_status` | `request_number`, `portal_status` (text as shown), `status` (mapped: `submitted` \| `under_review` \| `returned` \| `approved` \| `rejected` \| `issued`), `portal_notes` |
| `verify_payment` | `sadad_bill_number`, `paid` (`"true"`/`"false"`), `paid_at` (as shown) |
| `download_license` | `license_number`, `new_expiry_date` (as shown, Hijri or Gregorian), `file_id` (from the files callback) |
| `lift_suspension` | `request_number`, `portal_status` (not implemented by the robot yet) |
| `reissue_license` | `request_number`, `portal_status` (not implemented by the robot yet) |
| `read_nafath_status` | `request_number`, `approved` (`"true"`/`"false"`), `read_at` (as shown) (not implemented by the robot yet) |
| `attach_documents` | `request_number`, `confirmation_number` (may be empty) (not implemented by the robot yet) |

**Proof in a staged case (renewal v5):** a `done` result of the step's own robot must carry
a non-empty `request_number` (`submit_renewal`), `paid` (`verify_payment`), `status`
(`check_status`), `file_id` (`download_license`), `approved` and `read_at`
(`read_nafath_status`), and the run of `submit_renewal`, `read_nafath_status` and
`attach_documents` at least one screenshot (§5.1). Without them the platform fails the run
(`SYSTEM_ERROR`, the missing values named): no stage is done without proof. Cases of the
older templates are not affected.

**Versions (every result, `done` or `failed`, §0):** the process output arguments
**`out_ContractVersion`** (String, the contract version the robot implements, `"3"`) and
**`out_RobotVersion`** (String, the robot package version, e.g. `"1.4.0"`). They are sent as
the top-level `contract_version` and `robot_version` of the result callback (§5.3), not
inside `output`.

The platform converts dates (Hijri → Gregorian with the existing extractor rules) and, for
`download_license`, runs the vision extractor on the PDF and cross-checks `new_expiry_date`
(renewal template v3 step 7 "robot + LLM"; step 9 in v2). Unknown `portal_status` text →
`status` empty and the
agent decides (or hands off to a human).

## 5. Callbacks (robot → platform)

**Paths and API versioning (2026-12-11):** the robot appends `/rpa/runs/...` to
`callback_base_url`, so the platform decides the version: with `RPA_CALLBACK_BASE_URL` set to
`<API>/api/v1` the robot calls `/api/v1/rpa/runs/...`; with the bare `<API>` (the default
today) it calls `/rpa/runs/...`, which keeps working unchanged. Both paths run the same
handlers, token checks and body caps. No contract version bump: the payload is the same.

All with header `Authorization: Bearer <callback_token>`. Timeout 30 s, 3 attempts with
5 s / 15 s back-off. **A failed callback never fails the transaction**: log a warning and
continue. If the result callback never arrives, the run goes stale (`LOCK_TIMEOUT`) and the
agent/human decides; the robot's `out_BW_Output` and Orchestrator logs keep the outcome.

### 5.1 `POST {callback_base_url}/rpa/runs/{run_id}/steps` — multipart
- `meta` (JSON text): `{"seq": 20, "name": "login_nafath_requested", "status": "running",
  "message": "في انتظار موافقة نفاذ", "data": {"nafath_number": "42"}}`
- `screenshot` (optional file, PNG/JPEG ≤ 5 MB).
- Send `running` when a milestone starts and `success`/`failed` when it ends (same `seq`).
  The first callback moves the run from `ready` to `running`.

Fixed step names and `seq` (the live panel and the mock use exactly these):

| seq | name | Actions | Screenshot |
|---|---|---|---|
| 10 | `open_portal` | all | yes |
| 20 | `login_nafath_requested` | all | **no** (ID on screen) — `data.nafath_number` |
| 30 | `login_done` | all | yes |
| 40 | `open_license` | all | yes |
| 50 | `check_existing_request` | `submit_renewal` | yes |
| 60 | `fill_renewal_form` | `submit_renewal` | yes |
| 70 | `submit_request` | `submit_renewal` | yes |
| 80 | `read_bill` | `submit_renewal`, `verify_payment` | yes |
| 85 | `read_nafath_status` | `read_nafath_status` | yes |
| 88 | `attach_documents` | `attach_documents` | yes |
| 90 | `read_status` | `check_status` | yes |
| 100 | `download_license` | `download_license` | yes |
| 110 | `logout` | all | no |

`login_nafath_requested` makes the platform create (or reuse) the human task
"موافقة نفاذ" (renewal template v3 step 2, step 4 in v2; SLA 5 minutes) assigned to the
**Nafath owner of the
portal account** (`portal_accounts.nafath_owner_user_id`, set by an admin), with the
Nafath number. The owner was already told before the run started (§1).

### 5.2 `POST {callback_base_url}/rpa/runs/{run_id}/files` — multipart
`kind` (`license_pdf`) + `file` (PDF ≤ 10 MB). Returns `{"file_id": 77}`; put it in the output.

### 5.3 `POST {callback_base_url}/rpa/runs/{run_id}/result` — JSON
```json
{"status": "done", "output": {"request_number": "...", "...": "..."},
 "error_code": null, "error_message": null,
 "contract_version": "3", "robot_version": "1.4.0"}
```
or `{"status": "failed", "output": {}, "error_code": "NAFATH_TIMEOUT", "error_message": "...",
"contract_version": "3", "robot_version": "1.4.0"}`. A `contract_version` other than the
platform's fails the run with `ROBOT_CONTRACT_MISMATCH` (§0).

The callback is idempotent for the result **as the platform stored it**: the same result
sent again is acknowledged (204), a different one is 409. A `done` result the platform
could not accept (an output key of §4 missing, or in a staged case a proof value or the
screenshot missing) is acknowledged once and stored as `failed` / `SYSTEM_ERROR`; the
same `done` sent again is then a different result and answers **409**. This is intended:
the run is over and the robot must not retry that callback; the 409 changes nothing. The
next attempt is a new run.

## 6. Error codes

Business exceptions are thrown as `BusinessRuleException` with the message
`"<CODE>: <Arabic text>"`; `SetTransactionStatus` splits it into `error_code` /
`error_message`. System exceptions are reported as `SYSTEM_ERROR` with the exception type
and message.

| `error_code` | When | What the platform does |
|---|---|---|
| `INVALID_INPUT` | missing/invalid input key or unknown `contract_version` | fail the step, alert the licensing manager |
| `LOGIN_FAILED` | credential rejected / account locked | human task to the Nafath owner |
| `NAFATH_TIMEOUT` | Nafath not approved within `NafathTimeoutSeconds` | task reminder, agent may `retry` |
| `LICENSE_NOT_FOUND` | license number not found in the account | human task (check data) |
| `NOT_ELIGIBLE` | portal refuses renewal (violations, missing Civil Defense, …); message = portal text | agent reads the reason, human task |
| `REQUEST_NOT_FOUND` | `request_number` not found | agent runs `check_status` / human task |
| `UNEXPECTED_TERMS` | any terms/pledge/payment screen | stop, human task with the screenshot |
| `PORTAL_CHANGED` | an expected element is missing (selector failed after retries) | alert the RPA owner |
| `PORTAL_UNAVAILABLE` | portal down / maintenance page | agent `retry` later |
| `SYSTEM_ERROR` | any other exception | agent `retry` once, then human |
| `LOCK_TIMEOUT` | set by the platform, not the robot: run not started / no callback in time | release the account, agent decides |
| `TAB_CLOSED` | set by the platform: the launching tab closed (beacon) or stopped sending heartbeats | release the account; agent runs `check_status` before any new submission |
| `ROBOT_CONTRACT_MISMATCH` | set by the platform: the result's `contract_version` (`out_ContractVersion`) is not the platform's (§0) | output not stored, the agent does not act; task to the licensing manager; update the robot |
| `PORTAL_REFUSED_FILE` | `attach_documents` (reserved, v5): the portal refused one of the files; message = which file and the portal's text | a failed run like any other: after 3 failed runs the step is handed to the licensing manager, who replaces the file and attaches it by hand (a task asking for the replacement file is not built) |

## 7. REFramework edits, step by step (UiPath Studio)

Assumes a standard REFramework project (`Main.xaml` state machine: *Initialization →
Get Transaction Data → Process Transaction → End Process*, `Data/Config.xlsx`,
`Framework/*.xaml`). Activity names are from current UiPath packages
(`UiPath.System.Activities`, `UiPath.UIAutomation.Activities`, `UiPath.WebAPI.Activities`);
if your Studio shows a different name, use the equivalent activity.

### Step 0 — Prepare
1. Commit the current `Balady_License` project (or copy the folder) so you can go back.
2. Open it in Studio. In *Manage Packages* update `UiPath.System.Activities`,
   `UiPath.UIAutomation.Activities` and install/update `UiPath.WebAPI.Activities` (HTTP
   Request, Deserialize JSON).
3. Note where login happens today (usually `InitAllApplications.xaml`); Step 5 moves it.

### Step 1 — `Data/Config.xlsx`
**Settings** sheet (Name / Value):

| Name | Value |
|---|---|
| `OrchestratorQueueName` | `BW_Balady_Renewal` (unattended mode only) |
| `OrchestratorQueueFolder` | `BaladyWatch` |
| `BaladyUrl` | portal start URL used today |
| `NafathTimeoutSeconds` | `300` |
| `ContractMajorVersion` | `3` |
| `RobotVersion` | the package version you publish, e.g. `1.4.0` (keep it equal to *Project → Settings → Version*) |

**Constants** sheet: `MaxRetryNumber` = `0` (no in-robot retry; §1). Add
`CallbackTimeoutMs` = `30000`, `CallbackAttempts` = `3`.

**Assets** sheet: remove any hard-coded Balady username/password rows. Credentials are
read at runtime from the asset named after the portal account (Step 5, BW_Login).

**New sheet `StatusMap`** (columns `PortalText`, `Status`): the exact portal status texts
→ `submitted` / `under_review` / `returned` / `approved` / `rejected` / `issued`. Read it in
`InitAllSettings` like the other sheets, so the mapping changes without editing workflows.

### Step 2 — Orchestrator (Automation Cloud) and the user PCs
1. Create folder `BaladyWatch`. Add every user who will press "تشغيل الروبوت" to the
   folder with a role that can run processes, and give each an **attended** license
   (Attended, Citizen Developer or Automation Developer user license).
2. *Manage Access → Access Rules*: enable **personal automation / attended robots** for
   those users (Assistant only shows processes of folders the user belongs to).
3. Create **Credential** asset `BW_Portal_balady_main` (username = the Nafath login ID of
   the account, password if the portal asks for one).
4. On each user PC: UiPath Assistant/Robot signed in to the tenant (interactive sign-in),
   connected to Orchestrator, and the **UiPath Robot JavaScript add-on** installed on that
   machine (UiPath admin guide, "About the Robot JavaScript SDK"). Open the platform once and accept the RobotJS consent
   dialog (two steps), or have IT set the machine variable `UIPATH_ROBOTJS_ALLOWLIST` to
   the platform URL to skip it.
5. Later, unattended mode only: queue `BW_Balady_Renewal` (*Auto retry* **No**, *Enforce
   unique references* **Yes**), an unattended robot, and an External Application
   (scopes `OR.Queues`, `OR.Jobs`, `OR.Folders.Read`) for the Bridge.

### Step 3 — `Main.xaml` arguments and variables
1. **Arguments** (Main.xaml → Arguments panel):
   - `in_BW_Input` — In — String — default `""`.
   - `out_BW_Output` — Out — String.
   - `out_ContractVersion` — Out — String (contract 3, §0).
   - `out_RobotVersion` — Out — String.
2. Change the type of `TransactionItem` to `Dictionary(Of String, String)` (variables
   panel → Variable type → Browse → `System.Collections.Generic.Dictionary<String,String>`).
   Update the matching argument type in `GetTransactionData.xaml`, `Process.xaml`,
   `SetTransactionStatus.xaml` and `RetryCurrentTransaction.xaml` (Studio flags each one).
3. Add variables (scope *Main*): `BW_CallbackToken` — `SecureString`;
   `BW_Output` — `Dictionary(Of String, Object)` = `New Dictionary(Of String, Object)`.
4. Pass `in_BW_Input`, `BW_CallbackToken` and `BW_Output` to `GetTransactionData.xaml`,
   `Process.xaml` and `SetTransactionStatus.xaml` (each *Invoke Workflow File* →
   *Import Arguments*).

### Step 4 — `Framework/GetTransactionData.xaml` (one transaction from the input)
Replace the body with an **If**:
- **`in_TransactionNumber = 1 AndAlso Not String.IsNullOrWhiteSpace(in_BW_Input)`**
  (attended): **Invoke** `BalladyWatch\BW_ParseInput.xaml` with `in_Json = in_BW_Input`
  → `out_TransactionItem`, `out_CallbackToken`; `out_TransactionID =
  "BW-RUN-" + out_TransactionItem("run_id")`.
- **Else If** `in_BW_Input` is empty and `in_TransactionNumber = 1` (unattended, later):
  **Get Transaction Item** (queue `in_Config("OrchestratorQueueName")`, folder
  `in_Config("OrchestratorQueueFolder")`) → if not Nothing, serialize its `SpecificContent`
  to JSON and invoke `BW_ParseInput` the same way.
- **Else**: `out_TransactionItem = Nothing` (End Process after the single transaction).

### Step 5 — new folder `BaladyWatch/` with shared workflows
Create these workflows (right-click project → *Add → Folder*, then *New → Workflow*):

**`BaladyWatch/BW_ParseInput.xaml`**
- Arguments: `in_Json` (String), `in_Config` (Dictionary(Of String, Object)),
  `out_Run` (Dictionary(Of String, String)), `out_CallbackToken` (SecureString).
- Body:
  1. **Deserialize JSON** `in_Json` → `jo` (JObject). Invalid JSON →
     **Throw** `New BusinessRuleException("INVALID_INPUT: in_BW_Input")`.
  2. `out_Run = New Dictionary(Of String, String)`; **For Each** `key` in
     `{"contract_version","run_id","case_ref","action","branch_code","license_number",
     "cr_number","request_number","portal_account","callback_base_url"}`:
     `out_Run(key) = If(jo(key) Is Nothing, "", jo(key).ToString.Trim)`.
  3. `out_CallbackToken = New System.Net.NetworkCredential("",
     If(jo("callback_token") Is Nothing, "", jo("callback_token").ToString)).SecurePassword`.
  4. **Validation** (each failure → `BusinessRuleException("INVALID_INPUT: <field>")`):
     - `out_Run("contract_version").Split("."c)(0) = in_Config("ContractMajorVersion").ToString`
     - `run_id`, `action`, `license_number`, `portal_account` not empty
     - `action` in `{"submit_renewal","check_status","verify_payment","download_license"}`
     - `request_number` not empty when `action` is `verify_payment` or `download_license`.
       `check_status` with an empty `request_number` is the status check after a
       submission of unknown outcome (§1): look for an open renewal request of
       `license_number` (same screen as seq 50); none → `REQUEST_NOT_FOUND`.
  5. **Add Log Fields**: `bw_run_id`, `bw_case_ref`, `bw_action`.
  6. Never log `in_Json` (it contains the token).

**`BaladyWatch/BW_ReportStep.xaml`**
- Arguments: `in_Run`, `in_CallbackToken` (SecureString), `in_Config`, `in_Seq` (Int32),
  `in_Name` (String), `in_Status` (String: `running`|`success`|`failed`), `in_Message`
  (String), `in_Data` (Dictionary(Of String, String), may be Nothing), `in_TakeScreenshot`
  (Boolean).
- Body (whole body inside **Try Catch**, catch `Exception` → **Log Message** Warn
  `"BW callback failed: " + exception.Message` and continue — never rethrow, except on a
  409, see 4):
  1. If `in_Run("callback_base_url")` is empty → Log Message Info and exit (offline mode).
  2. If `in_TakeScreenshot`: **Take Screenshot** (screen) → **Save Image** to
     `Path.Combine(Path.GetTempPath(), "bw_" + in_Run("run_id") + "_" + in_Seq.ToString + ".png")`.
  3. Build `meta` with **Serialize JSON** (or a `JObject`): `seq`, `name`, `status`,
     `message`, `data`.
  4. **Retry Scope** (NumberOfRetries = `in_Config("CallbackAttempts")`, RetryInterval 5 s)
     containing **HTTP Request**:
     - Method `POST`, URL `in_Run("callback_base_url") + "/rpa/runs/" + in_Run("run_id") + "/steps"`
     - Header `Authorization` = `"Bearer " + New System.Net.NetworkCredential("", in_CallbackToken).Password`
     - Body: *multipart/form-data* — form field `meta` = the JSON text; file field
       `screenshot` = the PNG path (only if taken)
     - Timeout `in_Config("CallbackTimeoutMs")`
     - Condition: status code 2xx. A step sent again is answered 2xx, so a retry is safe.
     - **409 is not success and is never retried**: the run is over on the platform
       (cancelled, tab closed, timed out, or its result already recorded: §1, §5.3) and
       the callback changed nothing. Leave the Retry Scope at once, log a warning and
       stop the transaction: no further portal action for this run. It is the one
       exception to "never rethrow" above: throw a `BusinessRuleException` (the
       REFramework does not retry it) with `SYSTEM_ERROR: the run is over on the
       platform`. The result callback of Step 8 then also answers 409 and is not retried.
  5. **Delete File** the PNG (in a *Finally*).
- Do not log the token, the request headers or the response body.

**`BaladyWatch/BW_UploadFile.xaml`** — same pattern as `BW_ReportStep`, URL
`.../files`, form field `kind`, file field `file`; output `out_FileId` (String) from the
JSON response (**Deserialize JSON** → `("file_id").ToString`). On failure output `""`.

**`BaladyWatch/BW_ReportResult.xaml`** — arguments `in_Run`, `in_CallbackToken`,
`in_Config`, `in_Status` (`done`|`failed`), `in_Output` (Dictionary(Of String, Object)),
`in_ErrorCode`, `in_ErrorMessage`; JSON body as §5.3 including `contract_version` =
`in_Config("ContractMajorVersion").ToString` and `robot_version` =
`in_Config("RobotVersion").ToString`; same Retry Scope / Try Catch rules.

**`BaladyWatch/BW_Login.xaml`** — move the existing login sequence here (out of
`InitAllApplications.xaml`, because the Nafath number must be reported with the run's
context):
1. If already logged in (an element only visible after login, e.g. the account menu,
   with **Check App State**/**Element Exists**, 5 s) → report `login_done` and exit.
2. **Get Credential** asset `"BW_Portal_" + in_Run("portal_account")`
   (folder `in_Config("OrchestratorQueueFolder")`).
3. Type the login ID (**Type Into**; *Secure text* for the password if any).
4. Read the Nafath number shown on the page (**Get Text**) → BW_ReportStep seq 20
   `login_nafath_requested`, status `running`, `in_Data = {"nafath_number": <text>}`,
   **no screenshot**.
5. **Check App State** / **Retry Scope** waiting for the post-login element up to
   `NafathTimeoutSeconds`. Timeout → BW_ReportStep seq 20 `failed` →
   **Throw** `BusinessRuleException("NAFATH_TIMEOUT: لم تتم موافقة نفاذ في الوقت المحدد")`.
   Rejected/invalid login message on the page → `LOGIN_FAILED`.
6. BW_ReportStep seq 20 `success`, then seq 30 `login_done` `success` with screenshot.

**`BaladyWatch/BW_OpenLicense.xaml`** — search the license by `in_Run("license_number")`
(reuse the existing navigation). Not found → `LICENSE_NOT_FOUND`. Report seq 40.

**`BaladyWatch/BW_Guard.xaml`** — called before every click that confirms something: if
a terms dialog, a pledge/consent checkbox, or a payment button/page is visible →
screenshot + `UNEXPECTED_TERMS`. (The renewal form has no pledges, so the guard never
ticks anything.)

### Step 6 — action workflows (wrap the existing Balady_License logic)
Each takes `in_Run`, `in_CallbackToken`, `in_Config`, `io_Output`
(Dictionary(Of String, Object)) and calls BW_ReportStep at the fixed `seq` (§5.1):
`running` before, `success` after. Each starts with seq 10 `open_portal` (check the portal
page is loaded, screenshot).

- **`BaladyWatch/Action_SubmitRenewal.xaml`**
  1. BW_Login → BW_OpenLicense.
  2. seq 50 `check_existing_request`: if the portal shows an open renewal request for
     this license → read its number into `io_Output("request_number")`,
     `io_Output("already_submitted") = "true"`, read `portal_status`, go to 5. (A re-run
     never submits twice.)
  3. seq 60 `fill_renewal_form`: the existing form-filling sequence. Portal refusal
     (eligibility message) → `NOT_ELIGIBLE: <portal text>`.
  4. seq 70 `submit_request`: BW_Guard, then click submit; read the request number →
     `io_Output("request_number")`, `already_submitted = "false"`.
  5. seq 80 `read_bill`: read SADAD bill number and amount → `sadad_bill_number`,
     `fee_amount` (digits and `.` only). **Do not click pay.** No bill yet → both empty.
- **`Action_CheckStatus.xaml`** — BW_Login → open request `in_Run("request_number")`
  (not found → `REQUEST_NOT_FOUND`) → seq 90 `read_status`: `portal_status`,
  `portal_notes`, and `status` from the `StatusMap` sheet (no match → empty).
- **`Action_VerifyPayment.xaml`** — BW_Login → open the request/bill → seq 80
  `read_bill`: `sadad_bill_number`, `paid`, `paid_at`.
- **`Action_DownloadLicense.xaml`** — BW_Login → BW_OpenLicense → seq 100
  `download_license`: download the PDF (**Wait for Download**, or a loop on the download
  folder), BW_UploadFile `kind = license_pdf` → `file_id`; read `license_number`,
  `new_expiry_date`; delete the local PDF.
- All: seq 110 `logout` at the end.

### Step 7 — `Process.xaml`
1. Arguments: `in_TransactionItem` (now Dictionary(Of String, String) = the run),
   `in_CallbackToken`, `io_Output`.
2. `io_Output = New Dictionary(Of String, Object)`.
3. **Switch** (TypeArgument String) on `in_TransactionItem("action")` → invoke the
   matching `Action_*.xaml`. Default case → `INVALID_INPUT: action`.
4. No Try/Catch here: exceptions must reach the REFramework (Business vs System).

### Step 8 — `Framework/SetTransactionStatus.xaml`
Replace the queue-specific *Set Transaction Status* activities with an **If**
`in_BW_Input` is empty (unattended → keep *Set Transaction Status* with **Output** =
`io_Output`). In every branch, before that:
- **Success:** BW_ReportResult `done`, `io_Output`.
- **Business exception:** `code = in_BusinessException.Message.Split(":"c)(0).Trim`,
  `msg` = the rest; BW_ReportStep for the current step `failed` with screenshot;
  BW_ReportResult `failed`, `code`, `msg`.
- **System exception:** BW_ReportStep `failed` with screenshot; BW_ReportResult
  `failed`, `SYSTEM_ERROR`, `in_SystemException.GetType.Name + ": " + in_SystemException.Message`.
- Then `out_BW_Output = Newtonsoft.Json.JsonConvert.SerializeObject(io_Output)`,
  `out_ContractVersion = in_Config("ContractMajorVersion").ToString`, `out_RobotVersion =
  in_Config("RobotVersion").ToString` (pass them back to Main) and **Remove Log Fields** `bw_run_id`, `bw_case_ref`, `bw_action`.

The token and credentials must never reach logs: check every *Log Message* you add.

### Step 9 — `Framework/InitAllApplications.xaml` / `CloseAllApplications.xaml`
- Init: only open the browser on `in_Config("BaladyUrl")` (login moved to BW_Login).
- Close: log out if logged in, close the browser.
- Selectors: keep the existing ones; wrap critical **Click**/**Get Text** in a Try Catch
  that rethrows `New BusinessRuleException("PORTAL_CHANGED: " + <element name>)` only for
  `SelectorNotFoundException`.

### Step 10 — Test, then publish
1. **Offline test (no platform):** in Studio, *Debug File* on `Main.xaml` with
   `in_BW_Input` set to a JSON as §3 with `"callback_base_url": ""`. Check the logs and
   `out_BW_Output`. Test `check_status` first (read-only), then `submit_renewal` only on a
   test branch license.
2. **From the browser (Robot JS), before P2.2 merges:** open
   `https://robotjs.uipath.com/test-page.html` (UiPath's demo page) on the same PC, accept
   the consent, check that `Balady_License` is listed and starts with an `in_BW_Input`.
   This proves the add-on, consent and the process list on that PC.
3. **With the platform (after P2.2):** `uvicorn api.main:app`, `RPA_PROVIDER=uipath`; the
   robot runs on the user's PC, so `RPA_CALLBACK_BASE_URL` must be reachable from it
   (`http://127.0.0.1:8000` when the API runs on the same PC).
4. Cases to run: valid `check_status`; Nafath not approved (→ `NAFATH_TIMEOUT` after
   300 s); wrong license number (→ `LICENSE_NOT_FOUND`); `submit_renewal` twice on the same
   license (second → `already_submitted = "true"`); callback URL down (run still finishes,
   warnings in logs, `out_BW_Output` set); a second user presses run while the first runs
   (→ queued, shown in the queue); `ContractMajorVersion` set to `2` in Config (→ the run
   fails with `ROBOT_CONTRACT_MISMATCH`, the task goes to the licensing manager; set it
   back to `3`); the diagnostics page shows your `RobotVersion` as the last robot version.
5. Publish: bump the version in *Project → Settings*, **Publish** to the tenant feed,
   update the process in folder `BaladyWatch`, check it appears in the users' Assistant.

## 8. Mock robot (platform side, P2.2)

`MockRobotClient` emits the same step names and `seq` (§5.1), the same output keys (§4)
and the same error codes (§6), driven by a scenario (`ok`, `nafath_timeout`,
`not_eligible`, `already_submitted`, …) so tests and the demo cover each path without
UiPath. It runs server-side when the robot definition's provider is `mock`, so the web
"تشغيل الروبوت" button works in the demo without Robot JS. A contract test checks the mock
against the tables in this file.

`ok` is the demo's happy path (P2.6): `verify_payment` reports `paid` `"true"` with today's
`paid_at`, `check_status` reports `status` `issued`, and `download_license` reports a
Gregorian `new_expiry_date` one year from today (the platform renews the asset with it when
the case closes; a Hijri date is not converted and is left for a person).

## 9. Platform data and configuration (P2.2)

**`portal_accounts`** — `key` (`balady_main`), `display_name_ar`, `portal` (`balady`),
`credential_asset` (`BW_Portal_balady_main`), `nafath_owner_user_id` and
`robot_operator_user_id` (admin settings, audited). One Balady account for every
commercial register; one robot operator per account.

**`robot_definitions`** — `key` (`balady_submit_renewal`, …), `display_name_ar`,
`uipath_process_name` (`Balady_License`), `action`, `mode` (`attended` | `unattended`),
`provider` (`uipath` | `mock`), `step_key` (template step it serves), `account_key`
(→ `portal_accounts.key`), `is_active`. **Managed by admins from the screen**
(`/admin/robot-definitions`, robots:manage, audited, no delete — deactivate instead). The
Portal Adapter seeds the four Balady defaults only when missing and never overwrites an
admin's edit. A process may serve several actions (`Balady_License` serves all four), but
one process + action at most once per tenant, and one active robot per step. Who may
press the button comes from the account's robot operator, not from the definition (owner
decision 2026-12-07, replaces `allowed_roles`).

| Variable | Meaning |
|---|---|
| `RPA_PROVIDER_DEFAULT` | `mock` (default) or `uipath` — provider for seeded robot definitions |
| `RPA_CALLBACK_BASE_URL` | URL the robot calls back (`http://127.0.0.1:8000` locally) |
| `RPA_START_TIMEOUT_MINUTES` | a `ready` run not started in time expires (default `10`) |
| `RPA_STALE_MINUTES` | a `running` run with no callback fails with `LOCK_TIMEOUT` (default `30`) |
| `RPA_HEARTBEAT_SECONDS` | how often the launching tab sends a heartbeat (default `15`) |
| `RPA_HEARTBEAT_TIMEOUT_SECONDS` | no heartbeat for this long fails the run with `TAB_CLOSED` (default `60`) |
| `APP_ENV` | `production` refuses `http://` web origins and callback URL (HTTPS only) |
| `UIPATH_*` | unattended mode only, later: base URL, identity URL, client id/secret, folder, queue |

## 10. Owner answers (2026-12-07)

1. Robots are **attended** (UiPath Assistant); there will be several robots for several
   processes. Each `robot` step has a "تشغيل الروبوت" button tied to its own robot
   definition, shown only to users allowed on the task. Unattended + queue stays in the
   design for later.
2. **One Balady account** (`balady_main`) for all commercial registers: one run at a time,
   the rest wait in a queue shown in the UI. All Nafath approvals go to the account owner
   (admin setting), who is notified before the robot starts.
3. The renewal form has **no pledges**: no terms-acceptance step.

Second batch (2026-12-07, start of P2.2):

4. **One robot operator** per portal account sees the run button (replaces
   `allowed_roles`).
5. The platform is served over **HTTPS**.
6. **Tab closed** → the run is `failed` (`TAB_CLOSED`) and the `balady_main` lock is
   released.
7. A **robot diagnostics** page.

Still open (needed for P5, not for P2): the exact portal status texts for `StatusMap`.
