# Balady renewal as fixed stages: design (v5)

**Status:** design only, for the owner's decision; no code. **Branch:** `docs/renewal-stages-design`.
**Builds on:** `renewal-v4-design.md` (Masar, outcomes, batch robots), `renewal-v4.md`,
`step-outcomes.md`, DESIGN §5 (SLA) and §10 (email task links).

## 0. The owner's process (2026-12-23)

| # | Stage | Who | Proof (the stage cannot be done without it) |
|---|---|---|---|
| 1 | Masar clearance request | robot (batch) | Masar request number |
| 2 | Masar reply | robot (batch), or the licensing manager by hand | the reply: closure yes/no, text, date |
| – | *closure → closure decision → END* | licensing manager | transfer target or cancel reason (v4, unchanged) |
| 3 | Submit the renewal on Balady | robot | Balady request number + screenshot; **starts the 5-day document deadline** |
| 4 | Nafath approval | human (the account's Nafath owner), then a robot check | the robot's reading of the approval on Balady (§2.3); the person's confirmation alone is never proof |
| 5 | Request documents | system emails | both files uploaded: lease contract, Civil Defense safety certificate |
| 6 | Attach the documents on Balady | robot | screenshot / confirmation number of the attachment |
| 7 | Approve the fees | finance (`finance_approver`) | the decision (approve / reject + reason) |
| 8 | Pay through SADAD | accountant | the payment receipt (file) |
| 9 | Verify the payment | agent check | the portal's payment status read by the robot |
| 10 | Track until issued | robot | the issued status and its date |
| 11 | Download the license, update the expiry | robot | the license file + the new expiry date |
| 12 | Close and archive | system | the archive record (every proof present) |

## 1. What exists today (survey)

- **v3** (default): 8 steps, `submit_renewal` … `close_case`. **v4** (per-tenant switch,
  `case_settings`): the 3 Masar steps, then v3 renumbered. Branching by outcome
  (`next_by_outcome`), END after the closure decision.
- Steps are `robot` / `human` / `approval` / `agent_check`; tasks have states, `sla_stage`,
  evidence (`requires_evidence`), `check_result`.
- **Documents:** `POST /documents` (P2.5; content sniffed, 10 MB, S3, kinds `evidence`,
  `lease_contract`, `payment_receipt`, `other`); asset documents per license.
- **Email task links:** `task_links.py`. SHA-256 only, one use, bound to the recipient, the
  recipient **signs in**. People outside the licensing team may have no account, which is new
  here (§5).
- **Alerts and notifications:** `notify.py`, `mailer.py`, `Alert`, `Notification` rows, the
  live panel (`events.emit`), the SLA ladder (`sla.py`: reminder at 50%, copy to the manager
  at 100%, escalation at 150%).

## 2. Stages and their statuses

### 2.1 The model
A **stage** is a fixed, numbered milestone of the Balady renewal (1–12 above). It is a view
over the case's steps, not a second engine: each template step names its stage
(`StepDef.stage`, a new optional field), and several steps may share one stage (none today;
e.g. a future "check the attachment" step in stage 6). The case's current stage is the stage
of its first open step.

| Status | Meaning | From the steps |
|---|---|---|
| `not_started` | no step of the stage has begun | every step `pending` (not reached) |
| `running` | a robot or the system works on it | a robot step `running`/`claimed`, a waiting stage (Masar reply, tracking) |
| `needs_human` | a person must act | a `human`/`approval` task open, an escalated robot step, or stage 5 while either file is missing (the outside people are the ones acting) |
| `done_with_proof` | finished **and** its proof is stored | every step `done` and the stage's proof present |
| `blocked` | cannot move without a decision | the 5-day deadline expired (§4), the portal refused, a robot failed past its retries |

- **Stage 5 with a valid certificate on file:** only the certificate *request* is skipped;
  its proof is the attached existing file («شهادة الدفاع المدني سارية ومرفقة تلقائيًا»).
  Stage 5 is `done_with_proof` only when **both** files are present (the lease contract is
  always uploaded).
- **Cases ended by the closure decision:** stages 3–12 never ran. They are shown as «لا
  ينطبق» (`not_applicable`, a display value only, outside the five statuses), are never
  `done_with_proof`, and are left out of the per-stage and per-status counts (Q9).

### 2.2 No done without proof
- **Two levels, one service** (`engine.finish_step`, today `finish_task` and friends):
  - **A step** finishes with **its own** required output, declared on the step
    (`StepDef.proof`): the Balady request number and screenshot for `submit_renewal`, the
    receipt for `pay_sadad`, the reading for `nafath_verify`, and so on. A step that declares
    none (for example `nafath_approval`, the person's «تمت الموافقة») may finish without one.
  - **A stage** becomes `done_with_proof` only when all its steps are done **and** the
    stage's proof (table below) is present. The engine moves to the next stage only then: a
    step whose stage is not proven yet does not open the next stage's steps.
  - A missing step output is refused (`409 PROOF_MISSING`, Arabic): a robot result without
    its proof fields fails the run (not done); a person's «تم» without the file is refused,
    as `requires_evidence` does today.
- Proof kinds and storage:

| Stage | Proof | Stored |
|---|---|---|
| 1 | Masar request no. | `masar_requests.request_no` (exists) |
| 2 | reply (closure, text, date) | `masar_requests` (exists) |
| 3 | Balady request no. + screenshot | new `cases.portal_request_no`; screenshot in S3 (`documents`, kind `portal_screenshot`) |
| 4 | Nafath approved | the robot's step event (`robot_run_steps`), time and outcome; no personal data |
| 5 | lease contract + CD certificate | S3 `documents` (kinds `lease_contract`, `cd_certificate`), sniffed |
| 6 | attachment confirmation | S3 screenshot + optional confirmation no. in the step's result |
| 7 | the decision | `tasks.check_result` (the approval's decision and reason, as `decide()` writes it today) and the `task.approve` / `task.reject` audit row |
| 8 | SADAD receipt | S3 `documents` kind `payment_receipt` (exists) |
| 9 | payment status | `check_result` of the agent check (exists) |
| 10 | issued status + date | the robot's result |
| 11 | license file + new expiry | S3 (asset document) + `assets.expiry_date` (exists, `license_llm`) |
| 12 | archive record | `audit_log` `case.archive` + the list of the case's proofs |

- Files only in S3 (`documents`), referenced by id. No proof is a URL; links to a file are
  short-lived signed URLs made at read time, never stored. A token in any link is stored as
  SHA-256 only.

### 2.3 Nafath (stage 4)
Today a human task with a 5-minute SLA. Stage 4 gets **two steps**: `nafath_approval`
(human, unchanged) and `nafath_verify` (agent check run by the Balady robot, `stage=4`): the
robot reads the request's status on Balady and reports whether Nafath approval was received.
- If the robot observes the approval in the same session (the usual case), `nafath_verify`
  finishes at once with that observation as proof.
- If not, the person's «تمت الموافقة» finishes `nafath_approval` only (no proof needed for
  that step); stage 4 stays `running` until `nafath_verify` reads the approved status. The
  stage's proof is the robot's reading, never the person's confirmation alone.
- If the reading says "not approved" or fails past its retries, the stage turns
  `needs_human` (the person approves again) or `blocked` (robot failure). Open question Q4.

## 3. Where stages are shown

- **Case, license, branch, dashboard:** «المرحلة N من 12: <الاسم> — <الحالة>» (for example
  «المرحلة 5 من 12: طلب المستندات — بانتظار إجراء بشري»). v3/v4 cases without stages keep
  today's step view.
- **API:** `CaseItem.stage` / `CaseDetail.stages[]` = `{no, key, name_ar, status, proof: [...],
  deadline_at}`; `AssetItem.renewal_stage` (current stage of the open renewal, or null);
  branch and dashboard summaries count cases per stage and per status. Additive only (v1).
- **«بانتظار إجراء بشري»** (needs human action) page: every stage in `needs_human` or `blocked`
  across cases, **in the caller's branch scope** (`cases:read` + `branch_scope`), sorted by
  the nearest deadline (the 5-day deadline, else the task's SLA due time), then case id.
  Columns: branch, license, stage, what is needed, who, deadline (countdown). `GET
  /api/v1/stages/needs-action?limit&offset` (`X-Total-Count`). It complements `/me/tasks`
  (mine) with "everything my scope waits on".
- **Open closure decisions** (no stage number) are listed on the same page as a case-level
  row: «قرار الإغلاق: نقل الرخصة أو إلغاؤها», status `needs_human`, the task's SLA due time as
  its deadline. In general any open `human`/`approval` task of a v5 case appears, with its
  stage when it has one.

### 3.1 Notifications (in-app and email)

| Event | In-app (live panel + bell) | Email |
|---|---|---|
| Stage handoff (a stage done, the next starts) | the case's watchers (licensing manager of the branch) | none (noise) |
| Human needed (`needs_human`) | the assignee; the licensing manager | the assignee, with a task link (§5 for outsiders) |
| Deadline near (day 2 reminder, day 4 escalation, SLA 50%/100%) | assignee; at escalation the licensing manager and the regional manager | same people |
| Robot failure (retries exhausted, portal refused) | licensing manager; admin (robot settings) | licensing manager |
| Blocked (5-day deadline expired) | licensing manager, regional manager | both |

Recipients are found from roles and branch scope (`assignment.py`), never hard-coded.
In-app items carry ids only (`events.emit` rule); emails carry no license or CR numbers in
the subject (the body links to the platform).

## 4. The 5-day Balady document deadline

- Starts when stage 3 is `done_with_proof` (the Balady request number is the start):
  `cases.portal_deadline_at = submitted_at + RENEWAL_DOC_DEADLINE_DAYS` (env, default 5,
  calendar days; Q2).
- **Countdown** on the case and in the needs-action page («باقي 3 أيام لإرفاق المستندات»).
- **Reminder and escalation are fractions of the deadline**, so any configured length works:
  the reminder at 40% of it (day 2 of 5), the escalation at 80% (day 4 of 5), both rounded
  down to whole hours and always strictly before the expiry. `RENEWAL_DOC_DEADLINE_DAYS` is
  bounded 3–30 (a smaller value is refused at start-up, Arabic message).
  - **Reminder:** the document owners of stage 5 (and the licensing manager in copy).
  - **Escalation:** the licensing manager and the regional manager; the case turns red.
- **Expiry** (stages 5–6 not `done_with_proof`): the current stage turns `blocked` with
  «انتهت مهلة بلدي — يلزم إعادة تقديم الطلب»; the suggested action is **resubmission**: a
  button for the licensing manager that reopens stage 3 (new request number, new deadline);
  the old request number stays in the case's history.
- **The old request on Balady.** A resubmission tells the Balady robot that this run is a
  new attempt: the run's input carries `resubmission: true` and the expired request's number.
  The robot's "adopt an open renewal request, never submit twice" rule applies only to that
  same attempt; for a resubmission the robot first checks the old request's state (expired
  or cancelled by Balady → submit a new one; still open and accepting documents → report
  `OLD_REQUEST_STILL_OPEN` and stop, so a person decides, Q3).
- **What a resubmission resets.** Every proof of stages 3–6 is bound to the Balady request
  (`portal_request_no` and an `attempt` number on the case). A resubmission starts attempt
  N+1: stages 3, 4 and 6 return to `not_started` and need **new** proof bound to the new
  request; their old proof stays in the history but never counts for attempt N+1. Stage 5's
  **files** may be reused (a lease contract or a valid certificate does not depend on the
  Balady request): they are linked to attempt N+1 automatically if still valid **and not
  refused by Balady** (a file marked refused is never relinked), otherwise new upload links
  are sent (Q10). Stages 1–2 (Masar) are not reset.
- **A file refused by Balady** (`attach_documents` → `PORTAL_REFUSED_FILE`, with which file):
  that file is marked `refused_by_portal` (kept in the history, never relinked); stage 5
  returns to `needs_human` for that document only and a new upload link is issued for it
  (the deadline is unchanged); when it arrives, stage 6 runs again. Past the deadline this is
  a resubmission as above.
- Run by the step engine like the SLA
  and the Masar waiting stages (no new scheduler), `cases.deadline_stage` so nothing is
  sent twice.

## 5. Document upload by people outside the licensing team (stage 5)

- **Who:** lease contract → the contracts department manager; Civil Defense safety
  certificate → the Civil Defense officer. The addresses are **tenant settings**
  (`tenant_contacts`: `contracts_manager_email`, `civil_defense_officer_email`, optionally
  per region), edited by the admin (`settings:manage`), audited. Not hard-coded, not in env.
- **Skip the certificate:** if the branch has a Civil Defense asset whose current version is
  valid past the deadline and has a stored certificate file, it is attached automatically
  (a document link, not a copy) and that request is skipped with the reason as proof.
- **The upload link:** `{WEB_BASE_URL}/upload?token=...`, one per (task, document kind):
  - the token is random (≥ 32 bytes), **stored as SHA-256 only**, shown only in the email;
  - bound to **one task and one document kind**; expires with the 5-day deadline (never
    later), and on first successful upload (one use); revoked when the stage is done, the
    case closes or the deadline is reset (a resubmission issues new links);
  - **no account needed** (the recipients are outside the platform). This differs from
    today's task links (sign-in + recipient-bound): the risk is accepted because the link
    can only add one file to one task; it can read nothing (Q1);
  - the page shows only: the branch's name, the document asked for and the deadline: no
    license or CR number, no person's details, nothing else of the case;
  - the URL holds the token only (no ids, no names); the page is `no-store`, `Referrer-Policy:
    no-referrer`; the token is sent in the POST body, not logged (redacted like `Authorization`).
- **The upload:** `POST /api/v1/upload-links/upload` (multipart, token in a form field):
  content sniffed (PDF, JPEG, PNG), ≤ 10 MB (the documents limit), a virus scan if one is
  added later; stored as the task's document of that kind; audited (`document.upload_link`,
  actor `upload_link:<task id>`, the uploader's IP hash); rate-limited per IP and per token
  (stricter than signed-in routes, rule 8). A wrong/expired/used token is one Arabic 404
  for all cases (no hint which), after a constant-time hash compare.
- **IDOR:** the route takes no task or case id; everything comes from the token's row, which
  is looked up by hash and must be live; another tenant's or task's token cannot reach
  anything else.

## 6. From v3/v4 to the stages (template v5)

| Stage | v4 step today | v5 |
|---|---|---|
| 1 | `masar_clearance_request` | same, `stage=1` |
| 2 | `masar_clearance_reply` | same, `stage=2` |
| – | `closure_decision` | same (no stage number; ends the case) |
| 3 | `submit_renewal` | same + proof fields (request no., screenshot); starts the deadline |
| 4 | `nafath_approval` | same, `stage=4` (no step proof) |
| 4 | – | **new** `nafath_verify` (agent check run by the Balady robot, `stage=4`; its reading is the stage's proof) |
| 5 | – | **new** `request_documents` (system step: sends the upload links, waits for both files; the certificate skip) |
| 6 | – | **new** `attach_documents` (robot: attaches the two files on Balady) |
| 7 | `approve_fees` | same |
| 8 | `pay_sadad` | same |
| 9 | `verify_payment` | same |
| 10 | `track_request` | same |
| 11 | `download_license` | same |
| 12 | `close_case` | same + the archive record and the "every proof present" check |

- **Reused:** the engine, outcomes and END, batch and attended robots, `sla.py`, Masar
  waiting stages, documents and S3, task links, alerts.
- **New:** `StepDef.stage` and `StepDef.proof`, the proof rules in the finishing service,
  three steps (`nafath_verify`, `request_documents`, `attach_documents`), the deadline
  fields on `cases`, `tenant_contacts`, the upload-link table (`upload_links`: hash, task,
  kind, expires_at, used_at, revoked_at, tenant), the needs-action query, stage fields in
  the API.
- **Open cases:** none move. A case keeps the template version it opened with (v3 or v4);
  stages are shown for v5 cases only.
- **Switch:** v5 is chosen per tenant like v4 (`case_settings`), refused until the tenant has
  the contacts of §5 and the robots of stages 3, 4 (`nafath_verify`) and 6 (409 listing what
  is missing). A tenant
  may stay on v4.

## 7. Robot contracts affected

- **Balady robot (attended, `submit_renewal`):** its result must carry `portal_request_no`
  (string, ≤ 64) and a screenshot file; a result without them fails the run (§2.2). New
  input `resubmission` + the old request number (§4). Contract version bump
  (`docs/rpa/BALADY_ROBOT_CONTRACT.md`).
- **`submit_renewal` by hand** (robot off or failed; today the step is skipped or escalated to
  a person): the person finishes it with `POST /tasks/{task_id}/portal-submission` (body:
  `portal_request_no` ≤ 64, pattern-checked; a screenshot uploaded as a document of kind
  `portal_screenshot`), guarded like «تم» (assignee or escalated, branch scope), audited.
  The same step output as the robot's, so stage 3 is proven the same way and the deadline
  starts from the time entered (not in the future, not before the case opened).
- **New action `attach_documents`:** input: the two document download URLs (short-lived,
  signed, robot-only) and the Balady request number; output: confirmation screenshot and
  optional confirmation number. Errors: `PORTAL_REFUSED_FILE`, `REQUEST_NOT_FOUND`,
  `DEADLINE_PASSED`.
- **New action `read_nafath_status`** (Balady robot, used by `nafath_verify`): input: the
  Balady request number; output: `approved` true/false and the time read, plus a screenshot
  (no personal data). Errors: `REQUEST_NOT_FOUND`, `PORTAL_UNAVAILABLE`.
- **Tracking / download:** unchanged, plus the issued date in the tracking result.
- Masar robots: unchanged.

## 8. API and screens

| Endpoint | Guard | Notes |
|---|---|---|
| `GET /cases/{id}` | existing | `stages[]`, `deadline_at` added |
| `GET /assets`, branch, dashboard | existing | `renewal_stage` added; counts per stage |
| `GET /stages/needs-action` | `cases:read` + scope | §3 |
| `POST /tasks/{task_id}/portal-submission` | `tasks:complete` + scope (assignee or escalated) | stage 3 by hand (§7) |
| `POST /cases/{id}/resubmit` | `cases:resubmit` (licensing manager) + scope | only when `blocked` by the deadline; audited |
| `GET/PUT /admin/tenant-contacts` | `settings:manage` | §5, audited |
| `POST /upload-links/info` and `POST /upload-links/upload` | the token only, in the body (public, PUBLIC list) | §5; strict rate limit; both POST so the token is never in a URL |

Screens (web session): the stage bar on the case, the stage line on license/branch/dashboard,
the needs-action page, the countdown, the resubmit dialog, the admin contacts page, the
public upload page (minimal, Arabic, no navigation).

## 9. Security

- Rule 3/12: every new route guarded and scoped; tests per role, out-of-scope 404, other
  tenant 404; the needs-action page never lists another branch's case.
- Upload links: SHA-256 only; one task, one kind, one use, deadline-bound; uniform 404;
  no ids/PII in the URL or the page; token redacted from logs; strict rate limits; content
  sniffing and size limits; audited with an IP hash; no read access through a link.
- Proof files: S3 only, signed URLs made per request; robot file URLs robot-only and short.
- Emails: no license/CR numbers in subjects; recipients from tenant settings and roles.
- Public repository: fixtures use fake numbers and addresses only.

## 10. Tests

- Stage status from step states (table of §2.1); step outputs refused when missing; a stage
  not `done_with_proof` never opens the next stage.
- Nafath: «تمت الموافقة» finishes `nafath_approval` without proof; stage 4 stays `running`
  until `nafath_verify` reads approved; "not approved" → `needs_human`.
- Resubmission: attempt N+1 resets stages 3, 4, 6; old proof never counts; stage 5 files
  relinked only when still valid.
- Closure-ended cases: stages 3–12 `not_applicable`, out of the counts; an open closure
  decision appears on the needs-action page.
- The deadline: day 2 reminder, day 4 escalation, expiry → `blocked`, resubmission resets.
- Certificate skip when a valid CD file exists; not when expired or missing.
- Upload links: hash only in the DB; one use; expiry; revoked after done; wrong kind; another
  task/tenant; uniform 404; file sniffing and size; rate limit; audit row.
- Needs-action: scope per role, sort by deadline, other tenant invisible.
- Migration up/down; v3/v4 open cases unchanged; the per-tenant switch refusals.
- Robot contract: a result without proof fails the run.

## 11. Implementation PRs (proposal)

1. `StepDef.stage`, stage status in the API (read only), stage line on views.
2. Proof rule in the finishing service + Balady robot contract fields.
3. The deadline (fields, engine stages, resubmit).
4. Tenant contacts + upload links + the public upload route.
5. Template v5 (`nafath_verify`, stages 5 and 6), the switch, the `read_nafath_status` and
   `attach_documents` robot contracts.
6. Needs-action page API + notifications table. Then the web PRs.

## 12. Open questions for the owner

None open: the owner answered all ten on 2026-12-23 (§13). Still to come from the owner:
whether Balady allows extending the 5-day deadline (answer 3).

## 13. Owner answers (Mohamed, 2026-12-23)

1. **Upload without an account:** yes. The contracts manager and the Civil Defense officer
   upload with a one-time link, with no platform account (§5 as designed).
2. **The 5 days:** calendar days, counted from the moment of the submission on Balady
   (`portal_deadline_at = submitted_at + 5 days`, §4).
3. **At expiry:** resubmission. If Balady allows an extension, the owner will say so later;
   until then there is no "extend" action.
4. **Nafath proof:** the robot's reading of the request's status on Balady is enough
   (`nafath_verify`, §2.3); no screenshot from the person.
5. **Contacts:** one contracts manager and one Civil Defense officer per tenant for now; the
   setting is built so a region may get its own later (`tenant_contacts` keyed by tenant and
   an optional region, §5).
6. **The Civil Defense certificate:** it must stay valid at least until the end of the 5-day
   deadline to be attached automatically (and to be reused on a resubmission).
7. **Stage 6 by hand:** if the attach robot is off or fails, a team member attaches the files
   on Balady by hand and uploads the confirmation screenshot as the stage's proof (the same
   proof as the robot's, through a «تم» with evidence on `attach_documents`).
8. **Tenants without Masar:** shown as «المرحلة N من 10», counting only the stages that apply
   to them (stages renumbered from the submission).
9. **Cases ended by the closure decision:** stages 3–12 shown greyed out as «لا ينطبق»
   (§2.1).
10. **Resubmission and documents:** stage 5's files from the first attempt are reused when
    still valid (answer 6's rule), without asking for them again (§4).
