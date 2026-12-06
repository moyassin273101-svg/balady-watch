# Balady robot contract — `Balady_License` (UiPath REFramework)

> العقد بين المنصة (RPA Bridge، `orchestrator/`) وروبوت `Balady_License`، وخطوات تعديل
> مشروع الـ REFramework في UiPath Studio خطوة بخطوة. الـ Mock Robot في المنصة بيطبّق نفس
> العقد بالظبط، فأي تغيير هنا لازم يتعمل في الاتنين.

- **Status:** draft for P2.0 (owner edits the robot in Studio in parallel; the platform side
  lands in P2.2 `feat/backend-rpa-bridge`).
- **Design:** `docs/DESIGN.md` §3 (Balady template steps 3, 4, 7, 8, 9), §7 (RPA Bridge), §10.
- **API side:** `docs/API_CONTRACT_P2.md` → "Robot callbacks".

## 1. How a Robot Run flows

```
Temporal step (robot) ─► RPA Bridge: create robot_runs row + callback token
                       ─► UiPath Orchestrator: AddQueueItem (queue BW_Balady_Renewal)
                                 │  queue trigger starts Balady_License (REFramework)
                                 ▼
             Balady_License: Get Transaction Data ─► Process (action) ─► Set Transaction Status
                  │ every milestone: POST /rpa/runs/{run_id}/steps  (+ screenshot)
                  │ files (new license PDF): POST /rpa/runs/{run_id}/files
                  └ end: POST /rpa/runs/{run_id}/result   (+ queue item Output)
RPA Bridge ─► robot_run_steps / case_events (live panel) ─► Temporal resumes the case
```

- The **queue item is the transaction** (standard REFramework). One run = one queue item.
- Callbacks are the primary channel. As a fallback the Bridge polls the queue item
  (`GET /odata/QueueItems?$filter=Reference eq 'BW-RUN-<run_id>'`) and reads its `Status` and
  `Output`, so a lost result callback does not lose the outcome.
- **Orchestrator never retries a run by itself** (queue *Auto retry = No*). Retrying
  `submit_renewal` blindly could submit a second application; the platform decides retries
  (agent decision `retry` → a new run, usually `check_status` first).

## 2. Actions

| `action` | DESIGN §3 step | What the robot does | Stops before |
|---|---|---|---|
| `submit_renewal` | 3 (+ 4 Nafath) | log in, open the license, check for an existing request, fill and submit the renewal request, read the SADAD bill | **payment** |
| `check_status` | 8 | log in, open the request, read its status and notes | any change |
| `verify_payment` | 7 | log in, open the request/bill, read whether the bill is paid | any change |
| `download_license` | 9 | log in, download the issued license PDF, read the new expiry date | any change |

**Safety (DESIGN §10):** the robot never pays, never deletes or cancels anything on the
portal, and never accepts terms other than the pledges listed in Config `AllowedPledges`
(the ones the renewal form requires). Any other checkbox, terms dialog or payment screen →
`BusinessRuleException` `UNEXPECTED_TERMS` with a screenshot.

## 3. Input — queue item `SpecificContent`

Queue: **`BW_Balady_Renewal`** in folder **`BaladyWatch`**. `Reference` = `BW-RUN-<run_id>`
(queue setting *Enforce unique references = Yes*, so a duplicate add fails instead of
running twice). Priority: `High` when `days_left ≤ 7`, else `Normal`.

| Key | Type | Example | Notes |
|---|---|---|---|
| `contract_version` | String | `"1"` | robot rejects an unknown major version (`INVALID_INPUT`) |
| `run_id` | String | `"481"` | `robot_runs.id` |
| `case_ref` | String | `"BW-CASE-000123"` | for logs only |
| `action` | String | `"submit_renewal"` | one of §2 |
| `branch_code` | String | `"RYD-001"` | |
| `license_number` | String | `"4105123456"` | Balady license number (`assets.number`) |
| `cr_number` | String | `"1010123456"` | commercial register, if the form needs it; may be empty |
| `request_number` | String | `""` | Balady request number from an earlier `submit_renewal` (required for `check_status`, `verify_payment`, `download_license`) |
| `balady_account` | String | `"deraah-main"` | which Orchestrator **credential asset** to use: `BW_Balady_<balady_account>` |
| `callback_base_url` | String | `"http://127.0.0.1:8000"` | platform API base; empty = do not call back (offline testing) |
| `callback_token` | String | (random, 43 chars) | Bearer token for this run only; expires when the run ends |

No passwords, national IDs or personal data in the queue item: credentials stay in
Orchestrator assets. The callback token is visible to Orchestrator admins; it is accepted
only for this run and only until the run finishes (stored as SHA-256 in the platform).

## 4. Output

Sent in the result callback **and** set as the queue item `Output` (same keys), all values
strings or numbers (Orchestrator output values must be simple types):

| `action` | Output keys |
|---|---|
| `submit_renewal` | `request_number`, `already_submitted` (`"true"`/`"false"`), `sadad_bill_number`, `fee_amount` (SAR, decimal string), `portal_status` |
| `check_status` | `request_number`, `portal_status` (text as shown), `status` (mapped: `submitted` \| `under_review` \| `returned` \| `approved` \| `rejected` \| `issued`), `portal_notes` |
| `verify_payment` | `sadad_bill_number`, `paid` (`"true"`/`"false"`), `paid_at` (as shown) |
| `download_license` | `license_number`, `new_expiry_date` (as shown, Hijri or Gregorian), `file_id` (from the files callback) |

The platform converts dates (Hijri → Gregorian with the existing extractor rules) and, for
`download_license`, runs the vision extractor on the PDF and cross-checks `new_expiry_date`
(DESIGN §3 step 9 "robot + LLM"). Unknown `portal_status` text → `status` empty and the
agent decides (or hands off to a human).

## 5. Callbacks (robot → platform)

All with header `Authorization: Bearer <callback_token>`. Timeout 30 s, 3 attempts with
5 s / 15 s back-off. **A failed callback never fails the transaction**: log a warning and
continue (the Bridge falls back to polling the queue item).

### 5.1 `POST {callback_base_url}/rpa/runs/{run_id}/steps` — multipart
- `meta` (JSON text): `{"seq": 20, "name": "login_nafath_requested", "status": "running",
  "message": "في انتظار موافقة نفاذ", "data": {"nafath_number": "42"}}`
- `screenshot` (optional file, PNG/JPEG ≤ 5 MB).
- Send `running` when a milestone starts and `success`/`failed` when it ends (same `seq`).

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
| 90 | `read_status` | `check_status` | yes |
| 100 | `download_license` | `download_license` | yes |
| 110 | `logout` | all | no |

`login_nafath_requested` makes the platform create the human task "موافقة نفاذ"
(DESIGN §3 step 4, SLA 5 minutes) for the account owner with the Nafath number.

### 5.2 `POST {callback_base_url}/rpa/runs/{run_id}/files` — multipart
`kind` (`license_pdf`) + `file` (PDF ≤ 10 MB). Returns `{"file_id": 77}`; put it in the output.

### 5.3 `POST {callback_base_url}/rpa/runs/{run_id}/result` — JSON
```json
{"status": "done", "output": {"request_number": "...", "...": "..."},
 "error_code": null, "error_message": null}
```
or `{"status": "failed", "output": {}, "error_code": "NAFATH_TIMEOUT", "error_message": "..."}`.

## 6. Error codes

Business exceptions are thrown as `BusinessRuleException` with the message
`"<CODE>: <Arabic text>"`; `SetTransactionStatus` splits it into `error_code` /
`error_message`. System exceptions are reported as `SYSTEM_ERROR` with the exception type
and message.

| `error_code` | When | What the platform does |
|---|---|---|
| `INVALID_INPUT` | missing/invalid queue item key or unknown `contract_version` | fail the step, alert the licensing manager |
| `LOGIN_FAILED` | credential rejected / account locked | human task to the account owner |
| `NAFATH_TIMEOUT` | Nafath not approved within `NafathTimeoutSeconds` | task reminder, agent may `retry` |
| `LICENSE_NOT_FOUND` | license number not found in the account | human task (check data) |
| `NOT_ELIGIBLE` | portal refuses renewal (violations, missing Civil Defense, …); message = portal text | agent reads the reason, human task |
| `REQUEST_NOT_FOUND` | `request_number` not found | agent runs `check_status` / human task |
| `UNEXPECTED_TERMS` | unknown terms/checkbox/payment screen | stop, human task with the screenshot |
| `PORTAL_CHANGED` | an expected element is missing (selector failed after retries) | alert the RPA owner |
| `PORTAL_UNAVAILABLE` | portal down / maintenance page | agent `retry` later |
| `SYSTEM_ERROR` | any other exception | agent `retry` once, then human |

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
3. Note how the robot gets its work today (Excel/DataTable or queue). Steps 3–4 below
   change it to the queue if needed.

### Step 1 — `Data/Config.xlsx`
**Settings** sheet (Name / Value / Description):

| Name | Value |
|---|---|
| `OrchestratorQueueName` | `BW_Balady_Renewal` |
| `OrchestratorQueueFolder` | `BaladyWatch` |
| `BaladyUrl` | portal start URL used today |
| `NafathTimeoutSeconds` | `300` |
| `AllowedPledges` | `;`-separated exact texts of the pledges the renewal form requires |
| `ContractMajorVersion` | `1` |

**Constants** sheet: set `MaxRetryNumber` = `0` (with an Orchestrator queue, retries belong
to the queue, and we turn them off — see §1). Add `CallbackTimeoutMs` = `30000`,
`CallbackAttempts` = `3`, `ScreenshotsFolder` = `screenshots`.

**Assets** sheet: remove any hard-coded Balady username/password rows. Credentials are
read at runtime from the asset named in the queue item (Step 6).

### Step 2 — Orchestrator (Automation Cloud trial)
1. Create folder `BaladyWatch`; assign your robot/user to it.
2. Create **Credential** asset `BW_Balady_deraah-main` (username = Nafath login ID,
   password = the portal password if any). One asset per Balady account.
3. Create queue `BW_Balady_Renewal`: *Auto retry* **No**, *Enforce unique references*
   **Yes**, *Max # retries* 0.
4. After publishing (Step 10): create the process `Balady_License` in the folder and a
   **queue trigger** on `BW_Balady_Renewal` — minimum items 1, **max concurrent jobs 1**
   (one portal session per account).
5. For the platform (P2.2): *Admin → External Applications → Add* a confidential
   application with application scopes `OR.Queues`, `OR.Jobs`, `OR.Folders.Read`. Keep the
   client id/secret for `.env` (§9). Do not paste them in chat or commit them.

### Step 3 — `Main.xaml` variables
1. If `TransactionItem` is not already `QueueItem`, change its type to
   `UiPath.Core.QueueItem` (variables panel → Variable type → Browse →
   `UiPath.Core.QueueItem`).
2. Add variables (scope: *Main*):
   - `BW_Run` — `Dictionary(Of String, String)` — parsed queue item input.
   - `BW_Output` — `Dictionary(Of String, Object)` — `New Dictionary(Of String, Object)`.
   - `BW_CallbackToken` — `SecureString`.
3. Pass them as `In/Out` arguments to `Process.xaml` and `SetTransactionStatus.xaml`
   (Step 7, Step 8) — open each *Invoke Workflow File* → *Import Arguments*.

### Step 4 — `Framework/GetTransactionData.xaml`
1. If the robot reads Excel today: delete that sequence and use the standard REFramework
   body: **Get Transaction Item** — QueueName `in_Config("OrchestratorQueueName").ToString`,
   Folder Path `in_Config("OrchestratorQueueFolder").ToString`, output
   `out_TransactionItem`.
2. Keep the "no more data" behavior (`out_TransactionItem Is Nothing` → End Process).
3. Set `out_TransactionID` = `out_TransactionItem.Reference` (= `BW-RUN-<run_id>`) so logs
   and the Orchestrator transaction table show the run.

### Step 5 — new folder `BaladyWatch/` with shared workflows
Create these workflows (Right-click project → *Add → Folder*, then *New → Workflow*):

**`BaladyWatch/BW_ParseQueueItem.xaml`**
- Arguments: `in_TransactionItem` (QueueItem), `in_Config` (Dictionary(Of String,
  Object)), `out_Run` (Dictionary(Of String, String)), `out_CallbackToken` (SecureString).
- Body:
  1. `out_Run = New Dictionary(Of String, String)`.
  2. **For Each** `key` in `{"contract_version","run_id","case_ref","action","branch_code",
     "license_number","cr_number","request_number","balady_account","callback_base_url"}`:
     `out_Run(key) = If(in_TransactionItem.SpecificContent.ContainsKey(key) AndAlso
     in_TransactionItem.SpecificContent(key) IsNot Nothing,
     in_TransactionItem.SpecificContent(key).ToString.Trim, "")`.
  3. `out_CallbackToken = New System.Net.NetworkCredential("",
     in_TransactionItem.SpecificContent("callback_token").ToString).SecurePassword`
     (only if the key exists; else an empty SecureString).
  4. **Validation** (each failure → **Throw**
     `New BusinessRuleException("INVALID_INPUT: <field>")`):
     - `out_Run("contract_version").Split("."c)(0) = in_Config("ContractMajorVersion").ToString`
     - `out_Run("run_id")`, `action`, `license_number`, `balady_account` not empty
     - `action` in `{"submit_renewal","check_status","verify_payment","download_license"}`
     - `request_number` not empty when `action` ≠ `submit_renewal`.
  5. **Add Log Fields**: `bw_run_id`, `bw_case_ref`, `bw_action` (correlates Orchestrator
     logs with the platform).

**`BaladyWatch/BW_ReportStep.xaml`**
- Arguments: `in_Run`, `in_CallbackToken` (SecureString), `in_Config`, `in_Seq` (Int32),
  `in_Name` (String), `in_Status` (String: `running`|`success`|`failed`), `in_Message`
  (String), `in_Data` (Dictionary(Of String, String), may be Nothing), `in_TakeScreenshot`
  (Boolean).
- Body (whole body inside **Try Catch**, catch `Exception` → **Log Message** Warn
  `"BW callback failed: " + exception.Message` and continue — never rethrow):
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
     - Condition: status code 2xx (409 = already recorded → treat as success).
  5. **Delete File** the PNG (in a *Finally*).
- Do not log the token, the request headers or the response body.

**`BaladyWatch/BW_UploadFile.xaml`** — same pattern as `BW_ReportStep`, URL
`.../files`, form field `kind`, file field `file`; output `out_FileId` (String) from the
JSON response (**Deserialize JSON** → `("file_id").ToString`). On failure output `""`
(the platform still gets the PDF path in the logs; the agent hands off to a human).

**`BaladyWatch/BW_ReportResult.xaml`** — arguments `in_Run`, `in_CallbackToken`,
`in_Config`, `in_Status` (`done`|`failed`), `in_Output` (Dictionary(Of String, Object)),
`in_ErrorCode`, `in_ErrorMessage`; JSON body as §5.3; same Retry Scope / Try Catch rules.

**`BaladyWatch/BW_Login.xaml`** — move the existing login sequence here (out of
`InitAllApplications.xaml`, because the Nafath number must be reported with the run's
context, which only exists after the queue item is fetched):
1. If already logged in (check an element only visible after login, e.g. the account
   menu, with **Check App State**/**Element Exists**, 5 s) → report `login_done` and exit.
2. **Get Credential** asset `"BW_Balady_" + in_Run("balady_account")`
   (folder `in_Config("OrchestratorQueueFolder")`).
3. Type the login ID (**Type Into** with *Secure text* for the password if any).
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

**`BaladyWatch/BW_Guard.xaml`** — called before every click that confirms something:
if a terms dialog, a pledge not in `AllowedPledges`, or a payment button/page is visible →
screenshot + `UNEXPECTED_TERMS`. When ticking pledges, tick only those whose label text
exactly matches an `AllowedPledges` entry.

### Step 6 — action workflows (wrap the existing Balady_License logic)
Each takes `in_Run`, `in_CallbackToken`, `in_Config`, `io_Output`
(Dictionary(Of String, Object)) and calls BW_ReportStep at the fixed `seq` (§5.1):
`running` before, `success` after.

- **`BaladyWatch/Action_SubmitRenewal.xaml`**
  1. BW_Login → BW_OpenLicense.
  2. seq 50 `check_existing_request`: if the portal shows an open renewal request for
     this license → read its number into `io_Output("request_number")`,
     `io_Output("already_submitted") = "true"`, read `portal_status`, go to 5. (This makes
     a re-run safe: it never submits twice.)
  3. seq 60 `fill_renewal_form`: the existing form-filling sequence. Portal refusal
     (eligibility message) → `NOT_ELIGIBLE: <portal text>`. Call BW_Guard before ticking
     pledges.
  4. seq 70 `submit_request`: BW_Guard, then click submit; read the request number →
     `io_Output("request_number")`, `already_submitted = "false"`.
  5. seq 80 `read_bill`: read SADAD bill number and amount → `sadad_bill_number`,
     `fee_amount` (digits and `.` only). **Do not click pay.** If no bill yet, leave both
     empty.
- **`Action_CheckStatus.xaml`** — BW_Login → open request `in_Run("request_number")`
  (not found → `REQUEST_NOT_FOUND`) → seq 90 `read_status`: `portal_status`,
  `portal_notes`, and `status` mapped with a **Switch** on known portal texts (keep the
  mapping table in Config sheet *StatusMap* so it can change without republishing logic).
- **`Action_VerifyPayment.xaml`** — BW_Login → open the request/bill → seq 80
  `read_bill`: `sadad_bill_number`, `paid`, `paid_at`.
- **`Action_DownloadLicense.xaml`** — BW_Login → BW_OpenLicense → seq 100
  `download_license`: download the PDF (wait for the file with **Wait for Download** or a
  loop on the download folder), BW_UploadFile `kind = license_pdf` → `file_id`; read
  `license_number`, `new_expiry_date`; delete the local PDF.
- All: seq 110 `logout` at the end only if the queue is empty (keep the session for the
  next item otherwise — fewer Nafath approvals).

### Step 7 — `Process.xaml`
1. Arguments: add `io_Run`, `in_CallbackToken`, `io_Output` (from Step 3).
2. First activity: **Invoke** `BW_ParseQueueItem` → `io_Run`, `in_CallbackToken`
   (or do it in Main before Process, if you prefer — then pass them in).
3. `io_Output = New Dictionary(Of String, Object)`.
4. **Switch** (TypeArgument String) on `io_Run("action")` → invoke the matching
   `Action_*.xaml`. Default case → `INVALID_INPUT: action`.
5. No Try/Catch here: exceptions must reach the REFramework (Business vs System).

### Step 8 — `Framework/SetTransactionStatus.xaml`
In each of the three branches, **before** the existing *Set Transaction Status*:
- **Success:** BW_ReportResult `done`, `io_Output`; in *Set Transaction Status* set
  **Output** = `io_Output` (so the Bridge can poll it).
- **Business exception:** `code = in_BusinessException.Message.Split(":"c)(0).Trim`,
  `msg` = the rest; BW_ReportStep for the current step `failed` with screenshot;
  BW_ReportResult `failed`, `code`, `msg`.
- **System exception:** BW_ReportStep `failed` with screenshot; BW_ReportResult
  `failed`, `SYSTEM_ERROR`, `in_SystemException.GetType.Name + ": " + in_SystemException.Message`.
  (With `MaxRetryNumber = 0` there is no in-robot retry.)
- Then **Remove Log Fields** `bw_run_id`, `bw_case_ref`, `bw_action`.

The token and credentials must never reach logs: check every *Log Message* you add.

### Step 9 — `Framework/InitAllApplications.xaml` / `CloseAllApplications.xaml`
- Init: only open the browser on `in_Config("BaladyUrl")` (login moved to BW_Login).
  For the 10 `open_portal` step there is no run context yet, so `Action_*` reports seq 10
  right after parsing (check the page is loaded, screenshot).
- Close: log out if logged in, close the browser.
- Selectors: keep the existing ones; for every selector that fails, `PORTAL_CHANGED`
  (wrap critical **Click**/**Get Text** in a Try Catch that rethrows
  `New BusinessRuleException("PORTAL_CHANGED: " + <element name>)` only for
  `SelectorNotFoundException`).

### Step 10 — Test, then publish
1. **Offline test (no platform):** add `Tests/AddTestQueueItem.xaml` with **Add Queue
   Item** (queue `BW_Balady_Renewal`, Reference `BW-RUN-TEST-<n>`, SpecificContent as §3,
   `callback_base_url = ""`), then run Main in Debug. Check the Orchestrator transaction
   Output and the logs. Test `check_status` first (read-only), then `submit_renewal` only
   on a test branch license.
2. **With the platform (after P2.2):** `uvicorn api.main:app`, `RPA_PROVIDER=uipath`; the
   robot runs on the same PC, so `callback_base_url = http://127.0.0.1:8000`. A cloud
   robot needs a public HTTPS URL (tunnel) — not in P2.
3. Cases to run: valid `check_status`; Nafath not approved (→ `NAFATH_TIMEOUT` after
   300 s); wrong license number (→ `LICENSE_NOT_FOUND`); `submit_renewal` twice on the same
   license (second → `already_submitted = "true"`); callback URL down (run still succeeds,
   warnings in logs, Output set).
4. Publish: bump the version in *Project → Settings*, **Publish** to Orchestrator
   (tenant feed), update the process in folder `BaladyWatch` to the new version, create
   the queue trigger (Step 2.4).

## 8. Mock robot (platform side, P2.2)

`MockRobotClient` emits the same step names and `seq` (§5.1), the same Output keys (§4)
and the same error codes (§6), driven by a scenario (`ok`, `nafath_timeout`,
`not_eligible`, `already_submitted`, …) so tests and the demo cover each path. A contract
test checks the mock against the tables in this file.

## 9. Platform configuration (added to `.env.example` in P2.2)

| Variable | Meaning |
|---|---|
| `RPA_PROVIDER` | `mock` (default) or `uipath` |
| `UIPATH_BASE_URL` | `https://cloud.uipath.com/<org>/<tenant>/orchestrator_` |
| `UIPATH_IDENTITY_URL` | `https://cloud.uipath.com/identity_/connect/token` |
| `UIPATH_CLIENT_ID` / `UIPATH_CLIENT_SECRET` | External Application (Step 2.5) — secret, `.env` only |
| `UIPATH_FOLDER` | `BaladyWatch` (the Bridge sends its id as `X-UIPATH-OrganizationUnitId`) |
| `UIPATH_QUEUE` | `BW_Balady_Renewal` |
| `RPA_CALLBACK_BASE_URL` | URL the robot calls back (`http://127.0.0.1:8000` locally) |
| `RPA_CALLBACK_TTL_HOURS` | callback token lifetime cap (default `6`) |
| `BALADY_ACCOUNT_DEFAULT` | default `balady_account` (e.g. `deraah-main`) |

## 10. Open questions for the owner

1. Does `Balady_License` read work from Excel or a queue today, and is login in
   `InitAllApplications`? (Steps 3–4 and BW_Login assume the move.)
2. How many Balady accounts (one per CR?) → one credential asset each, and which branches
   map to which account (platform needs `branch → balady_account`).
3. The exact pledge texts for `AllowedPledges`, and the portal status texts for *StatusMap*.
4. Does the Automation Cloud trial give an unattended robot for the queue trigger, or do
   we run attended from Studio/Assistant during P2?
5. Daily `check_status` needs a Nafath approval whenever the portal session has expired —
   acceptable for the pilot, or should status checks be batched once a day per account?
