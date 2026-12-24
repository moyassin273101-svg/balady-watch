# Renewal stages: UI plan (web)

**Status:** plan only, no code. **Source design:** `docs/features/renewal-stages-design.md`
(v5, PR #150, owner answers 2026-12-23). **Contract checked:** `openapi.json` on `main`
at the time of writing (commit `e484c03`); `web/src/types/api.d.ts` and
`web/src/schemas/generated/zod.gen.ts` are generated from it and say the same.

Every field below is marked **EXISTS** (exact path + schema field in `openapi.json`) or
**MISSING** (the design names it, the contract does not have it yet). All examples use fake
values only; the repository is public.

## 1. Shared pieces (used by every stage)

### 1.1 The stage bar (`/cases/[id]`)
A horizontal bar of 12 numbered stages (10 for a tenant without Masar, owner answer 8) above
today's timeline in `web/src/app/cases/[id]/case-detail.tsx`. Each stage shows its number,
its Arabic name, a status chip and, when done, a "proof" link that opens the proof panel.
v3/v4 cases have no `stages` and keep today's step view unchanged.

| Status (API) | Chip text (MSA) | Colour |
|---|---|---|
| `not_started` | «لم تبدأ» | grey |
| `running` | «قيد التنفيذ» | blue |
| `needs_human` | «بانتظار إجراء بشري» | amber |
| `done_with_proof` | «مكتملة بإثبات» | green |
| `blocked` | «متوقفة» | red |
| `not_applicable` (display only) | «لا ينطبق» | greyed out, no link |

Stage line on license / branch / dashboard rows: «المرحلة 5 من 12: طلب المستندات — بانتظار
إجراء بشري».

### 1.2 Common states (every panel)
- **Loading:** skeleton of the bar and the panel (no spinner-only page).
- **Error:** the API's Arabic `detail` with the request id, and «إعادة المحاولة».
- **Out of scope / not found:** the existing `/cases/[id]/not-found.tsx` (the API answers 404).
- **Empty:** a v3/v4 case: no bar, today's timeline; a needs-action page with no rows:
  «لا توجد مراحل بانتظار إجراء ضمن نطاقك».
- **Waiting:** status `running` with the step's `waiting_ar` text when present.
- **Done:** status `done_with_proof` with the proof list (§1.3).

### 1.3 The proof panel
A side panel per stage listing its proofs: a file (name, uploaded at, «عرض» opens a
short-lived signed URL fetched at click time, never stored), a number (shown as text), or a
reading (approved yes/no and time). The UI never builds a file URL itself.

### 1.4 Fields shared by all stages

| Field | Status | Where |
|---|---|---|
| case id, ref, branch, template | EXISTS | `GET /api/v1/cases/{case_id}` → `CaseDetail.id`, `ref`, `branch_name`, `branch_code`, `template_kind` |
| steps in order, their state | EXISTS | `CaseDetail.timeline[]` (`TaskOut.seq`, `step_name`, `step_type`, `state`) |
| task due time, assignee, waiting text | EXISTS | `TaskOut.due_at`, `assignee`, `waiting_ar`, `waiting_for` |
| case documents | EXISTS | `CaseDetail.documents[]` (`CaseDocument.id`, `kind`, `filename`, `uploaded_at`, `uploaded_by`) |
| live updates | EXISTS | `GET /api/v1/cases/{case_id}/events/stream` (`CaseStateEvent`, `TaskStreamEvent`) |
| `stages[]` with `no`, `key`, `name_ar`, `status`, `proof[]`, `deadline_at` | MISSING | `CaseDetail.stages` |
| total stages for this tenant (12 or 10) | MISSING | `CaseDetail.stages` length is enough if the 10-stage form is returned renumbered; otherwise `CaseDetail.stage_total` |
| a step's stage number | MISSING | `TaskOut.stage` |
| current stage on lists | MISSING | `CaseItem.stage` (`GET /api/v1/cases`) |
| signed URL for a case document | MISSING | `CaseDocument` has no `download_url` (only `AssetDocument.download_url` + `expires_in` on `GET /api/v1/assets/{asset_id}/documents` EXISTS) |

## 2. The 12 stages

### Stage 1: Masar clearance request — «طلب إخلاء الطرف من مسار»
- **Screen:** stage bar + proof panel on `/cases/[id]`; no action (batch robot).
- **Who sees it:** everyone with `cases:read` in the branch scope.
- **States:** waiting «بانتظار تشغيل روبوت مسار الدفعي»; done «تم تقديم الطلب في مسار»;
  blocked «تعذّر تقديم طلب مسار، راجع سجل الروبوت».
- **Proof shown:** the Masar request number.

| Field | Status | Where |
|---|---|---|
| step state, waiting text | EXISTS | `CaseDetail.timeline[].state`, `waiting_ar` |
| Masar request open | EXISTS | `TaskOut.masar_request_open` |
| Masar request number | MISSING | `CaseDetail.stages[key=masar_request].proof[]` (no field exposes `masar_requests.request_no`) |
| robot failure reason | EXISTS | `GET /api/v1/cases/{case_id}/robot-runs` → `RobotRunItem.error`, `error_code` |

### Stage 2: Masar reply — «رد مسار»
- **Screen:** proof panel; manual reply form already on `/cases/[id]` (PR 4b).
- **Who:** licensing manager enters a manual reply; others read.
- **States:** waiting «بانتظار رد مسار»; needs_human (manual reply); done «ورد رد مسار:
  لا إغلاق»; closure → the closure-decision dialog and END (stages 3–12 «لا ينطبق»).
- **Proof:** closure yes/no, reply text, reply date.

| Field | Status | Where |
|---|---|---|
| manual reply | EXISTS | `POST /api/v1/tasks/{task_id}/masar-reply` → `MasarReplyIn.closure`, `reply_text`, `replied_at` |
| reply result | EXISTS | `MasarReplyOut.verdict`, `task` |
| closure decision | EXISTS | `POST /api/v1/tasks/{task_id}/closure-decision` → `ClosureDecisionIn.decision`, `reason`, `target_branch_id` |
| stored reply for a done stage (read) | MISSING | `CaseDetail.stages[key=masar_reply].proof[]` |
| case ended by closure | EXISTS | `CaseDetail.outcome`, `state` |

### Stage 3: Submit on Balady — «تقديم طلب التجديد في بلدي»
- **Screen:** proof panel; robot launch (existing robot card); **manual submission dialog**
  when the robot is off or failed: request number + screenshot upload.
- **Who:** licensing team (assignee or escalated, `tasks:complete`).
- **States:** running «الروبوت يقدّم الطلب»; needs_human «قدّم الطلب يدويًا وأدخل رقمه»;
  done «رقم طلب بلدي: REQ-0000 — بدأت مهلة المستندات (5 أيام)».
- **Proof:** Balady request number + screenshot. Form validation: number ≤ 64 characters;
  submitted time not in the future and not before the case opened; file PDF/JPEG/PNG ≤ 10 MB.

| Field | Status | Where |
|---|---|---|
| robot launch | EXISTS | `POST /api/v1/tasks/{task_id}/robot-run`, `TaskOut.can_run_robot`, `robot` |
| run steps + screenshots | EXISTS | `RobotRunDetail.steps[]` → `RobotRunStepOut.screenshot_url` |
| upload screenshot | EXISTS (kind value MISSING) | `POST /api/v1/documents` (`case_id`, `file`, `kind`); kind `portal_screenshot` is not accepted yet |
| manual submission | MISSING | `POST /api/v1/tasks/{task_id}/portal-submission` (`portal_request_no`, `submitted_at`, `document_id`) |
| Balady request number, attempt | MISSING | `CaseDetail.portal_request_no`, `attempt` |
| deadline start | MISSING | `CaseDetail.portal_deadline_at` |

### Stage 4: Nafath approval — «موافقة نفاذ»
- **Screen:** task card on `/tasks` and `/cases/[id]` with «تمت الموافقة»; proof panel shows
  the robot's reading.
- **Who:** the portal account's Nafath owner acts; others read.
- **States:** needs_human «وافق على الطلب في تطبيق نفاذ ثم اضغط تمت الموافقة»; running
  «بانتظار تحقق الروبوت من الموافقة في بلدي»; needs_human again «لم تظهر الموافقة في بلدي،
  أعد الموافقة»; done «تم التحقق من موافقة نفاذ».
- **Proof:** the robot's reading (approved, time). The person's click is never shown as proof.

| Field | Status | Where |
|---|---|---|
| «تمت الموافقة» | EXISTS | `POST /api/v1/tasks/{task_id}/complete` (`TaskComplete.note`, `outcome`) |
| SLA | EXISTS | `MyTaskOut.due_at`, `sla_stage`, `sla_ratio`, `overdue` |
| `nafath_verify` reading | MISSING (shape) | `TaskOut.check_result` EXISTS as a free object; keys `approved`, `read_at` are not in the contract |
| stage status running vs needs_human | MISSING | `CaseDetail.stages[key=nafath].status` |

### Stage 5: Request documents — «طلب المستندات»
- **Screen:** panel on `/cases/[id]` with two rows (lease contract, Civil Defense certificate),
  the countdown, and «إعادة إرسال الرابط» (not in the design yet, see requests). Plus the
  **public upload page** `/upload#token=…` (the token is in the URL fragment, §5.2): no
  navigation, no sign-in, shows only the branch name, the document asked for and the deadline.
- **Who:** licensing team reads; the contracts manager and the Civil Defense officer upload
  through the link (no account).
- **States:** needs_human «بانتظار رفع عقد الإيجار — باقي 3 أيام»; certificate skipped
  «شهادة الدفاع المدني سارية ومرفقة تلقائيًا»; file refused «رفضت بلدي الملف، أُرسل رابط
  جديد»; done «اكتمل المستندان». Public page: ready «ارفع عقد الإيجار لفرع النموذج قبل
  2026-01-05»; success «تم استلام الملف، شكرًا لك»; invalid link (a token that does not
  exist) «الرابط غير صالح»; used and expired only for a real token (§5.2); too many tries
  «محاولات كثيرة، حاول لاحقًا».
- **Proof:** both files (kinds `lease_contract`, `cd_certificate`).

| Field | Status | Where |
|---|---|---|
| upload a lease contract (signed in) | EXISTS | `POST /api/v1/documents`, kind `lease_contract` |
| kind `cd_certificate` | MISSING | `POST /api/v1/documents` kind value |
| per-document state (missing / uploaded / skipped / refused) | MISSING | `CaseDetail.stages[key=documents].proof[]` with `kind`, `state`, `document_id`, `reason` |
| link sent at / to whom (role only, no address) | MISSING | same item, `link_sent_at`, `recipient_role` |
| public page info | MISSING | `POST /api/v1/upload-links/info` (body `token`) → `branch_name`, `document_kind`, `expires_at` |
| public upload | MISSING | `POST /api/v1/upload-links/upload` (multipart: `token`, `file`) |

### Stage 6: Attach documents on Balady — «إرفاق المستندات في بلدي»
- **Screen:** robot card; by hand (owner answer 7): «تم» with the confirmation screenshot.
- **Who:** licensing team.
- **States:** running «الروبوت يرفق المستندات»; needs_human «أرفق المستندات يدويًا وارفع
  لقطة التأكيد»; blocked «انتهت مهلة بلدي — يلزم إعادة تقديم الطلب»; done.
- **Proof:** confirmation screenshot + optional confirmation number.

| Field | Status | Where |
|---|---|---|
| «تم» with evidence | EXISTS | `POST /api/v1/tasks/{task_id}/complete` (`evidence_file_id`), `TaskOut.requires_evidence` |
| screenshot upload | EXISTS | `POST /api/v1/documents` kind `evidence` |
| robot error code (`PORTAL_REFUSED_FILE`, …) | EXISTS | `RobotRunItem.error_code` |
| confirmation number | MISSING | `CaseDetail.stages[key=attach].proof[]` |

### Stage 7: Approve the fees — «اعتماد الرسوم»
- **Screen:** existing approval card (approve / reject + reason).
- **Who:** `finance_approver`; others read.
- **States:** needs_human «بانتظار اعتماد الرسوم»; done «اعتُمدت الرسوم» / «رُفضت: السبب».
- **Proof:** the decision and reason.

| Field | Status | Where |
|---|---|---|
| decide | EXISTS | `POST /api/v1/tasks/{task_id}/decide` (`TaskDecide.decision`, `note`) |
| stored decision | EXISTS | `TaskOut.check_result`, `outcome`, `completed_by`, `completed_at` |
| fee amount | MISSING | not in the design or the contract; shown only if the backend adds it |

### Stage 8: Pay through SADAD — «السداد عبر سداد»
- **Screen:** task card with receipt upload and «تم».
- **Who:** `accountant`.
- **States:** needs_human «ارفع إيصال السداد»; done «تم رفع الإيصال».
- **Proof:** the receipt file.

| Field | Status | Where |
|---|---|---|
| receipt upload | EXISTS | `POST /api/v1/documents` kind `payment_receipt` |
| «تم» with the receipt | EXISTS | `POST /api/v1/tasks/{task_id}/complete` (`evidence_file_id`), `TaskOut.evidence_file_id` |

### Stage 9: Verify the payment — «التحقق من السداد»
- **Screen:** proof panel (agent check).
- **Who:** read only.
- **States:** running «جارٍ التحقق من حالة السداد في البوابة»; done «تم التحقق: مسدَّد»;
  needs_human «لم يتأكد السداد، راجع الإيصال».
- **Proof:** the portal's payment status.

| Field | Status | Where |
|---|---|---|
| check result | EXISTS (free object) | `TaskOut.check_result` |
| agent steps | EXISTS | `GET /api/v1/cases/{case_id}/agent-steps` (`AgentStepOut`) |
| documented keys (`paid`, `read_at`) | MISSING | shape of `check_result` for `verify_payment` |

### Stage 10: Track until issued — «متابعة حتى الإصدار»
- **Screen:** proof panel; waiting text.
- **Who:** read only.
- **States:** running «بانتظار إصدار الرخصة»; done «صدرت الرخصة بتاريخ 2026-01-10».
- **Proof:** issued status + date.

| Field | Status | Where |
|---|---|---|
| waiting text | EXISTS | `TaskOut.waiting_ar` |
| issued date | MISSING | `CaseDetail.stages[key=tracking].proof[]` |

### Stage 11: Download the license, update the expiry — «تنزيل الرخصة وتحديث الانتهاء»
- **Screen:** proof panel with the license file and the new expiry.
- **Who:** read only.
- **States:** running; done «انتهاء الرخصة الجديد: 2027-12-31»; blocked on robot failure;
  **expiry unreadable** (missing, unreadable or Hijri in the robot result): needs_human
  «تعذّر قراءة تاريخ الانتهاء الجديد، أدخله يدويًا من صفحة الرخصة» with a link to the
  existing asset status/expiry update; the asset's old expiry is never shown as the new one.
- **Proof:** license file + new expiry date.

| Field | Status | Where |
|---|---|---|
| license file with signed URL | EXISTS | `GET /api/v1/assets/{asset_id}/documents` → `AssetDocument.download_url`, `expires_in`, `case_id` |
| new expiry read by this case | MISSING | `CaseDetail.stages[key=license].proof[]` (`new_expiry_date` from the case's own `download_license` result); never taken from `AssetItem.expiry_date`, which a later renewal overwrites |
| asset's current expiry (context only, not proof) | EXISTS | `GET /api/v1/assets/{asset_id}` → `AssetItem.expiry_date` |

### Stage 12: Close and archive — «الإغلاق والأرشفة»
- **Screen:** final banner on the case and the full proof list.
- **Who:** read only.
- **States:** done «أُغلقت الحالة وأُرشفت، جميع الإثباتات مكتملة»; blocked «لا يمكن الإغلاق:
  إثبات ناقص في المرحلة 6».
- **Proof:** the archive record.

| Field | Status | Where |
|---|---|---|
| closed at | EXISTS | `CaseDetail.closed_at`, `state` |
| archive record / missing proof list | MISSING | `CaseDetail.stages[key=archive].proof[]` |

## 3. Cross-stage screens

### 3.1 Needs-action page — «بانتظار إجراء بشري» (`/needs-action`)
Table: branch, license, stage, what is needed, who, deadline (countdown). Sorted by the
server. Closure decisions appear as «قرار الإغلاق: نقل الرخصة أو إلغاؤها». States: loading,
empty (§1.2), error, paged (`X-Total-Count`).

| Field | Status | Where |
|---|---|---|
| list | MISSING | `GET /api/v1/stages/needs-action?limit&offset` → items `case_id`, `case_ref`, `branch_name`, `asset_kind`, `stage_no`, `stage_name_ar`, `status`, `needed_ar`, `assignee_role`, `task_id`, `deadline_at` |

### 3.2 Countdown and resubmit dialog (licensing manager)
Countdown «باقي 3 أيام لإرفاق المستندات»; amber at the reminder, red at escalation. When
blocked: «إعادة تقديم الطلب» with a confirm dialog «سيُقدَّم طلب جديد في بلدي وتبدأ مهلة جديدة،
ويبقى رقم الطلب السابق في السجل».

| Field | Status | Where |
|---|---|---|
| deadline, reminder / escalation level | MISSING | `CaseDetail.portal_deadline_at`, `deadline_stage` |
| resubmit | MISSING | `POST /api/v1/cases/{case_id}/resubmit` |
| can the caller resubmit | EXISTS (permission list) / MISSING (permission name) | `GET /api/v1/me` → `MeOut.permissions`; `cases:resubmit` is not defined yet |
| previous attempts | MISSING | `CaseDetail.attempts[]` (`attempt`, `portal_request_no`, `ended_at`) |

### 3.3 Lists, branch, dashboard
| Field | Status | Where |
|---|---|---|
| asset's open case | EXISTS | `AssetItem.open_case_id` |
| asset's current stage | MISSING | `AssetItem.renewal_stage` |
| case list stage | MISSING | `CaseItem.stage` |
| counts per stage / status | MISSING | `GET /api/v1/dashboard/summary` → `DashboardSummary.cases_by_stage`, `cases_by_stage_status` (only `cases_by_state` EXISTS) |
| branch counts | MISSING | branch detail has no case counts (`BranchDetail`) |

### 3.4 Admin contacts — «جهات الاتصال» (`/admin/tenant-contacts`, `settings:manage`)
Two email fields with validation; save confirmation «تم حفظ جهات الاتصال».

| Field | Status | Where |
|---|---|---|
| read / save | MISSING | `GET/PUT /api/v1/admin/tenant-contacts` (`contracts_manager_email`, `civil_defense_officer_email`, `region_code`) |
| v5 switch refusal reasons | EXISTS (endpoint) / MISSING (v5 value + list) | `PUT /api/v1/admin/renewal-versions/{template_kind}` (`RenewalVersionSet`); the 409 listing what is missing is not described |

## 4. Requests to the backend

Grouped per endpoint; all additive under `/api/v1`.

1. **`GET /api/v1/cases/{case_id}` (`CaseDetail`)**: `stages[]` = `{no, key, name_ar, status,
   proof[], deadline_at}` with `status` an enum of the five values plus `not_applicable`;
   each `proof` item `{kind, label_ar, value, document_id, state, reason, at, link_sent_at, recipient_role}`; the UI addresses stages by the stable `key` (never the array index, since a tenant without Masar has 10 stages); also
   `portal_request_no`, `attempt`, `attempts[]`, `portal_deadline_at`, `deadline_stage`.
   Stage 4 proof (`approved`, `read_at`), stage 9 (`paid`, `read_at`), stage 10 (issued date), stage 11 (`new_expiry_date`, or a state for an unreadable date),
   stage 1 (Masar request no.).
2. **`TaskOut` / `MyTaskOut`**: `stage` (int, nullable).
3. **`GET /api/v1/cases` (`CaseItem`)**: `stage` `{no, name_ar, status}` or null.
4. **`GET /api/v1/assets` (`AssetItem`)**: `renewal_stage` (same shape) or null.
5. **`GET /api/v1/dashboard/summary`** and branch summaries: counts per stage and per status,
   excluding `not_applicable`.
6. **`GET /api/v1/stages/needs-action`**: new, fields of §3.1, `X-Total-Count`.
7. **`POST /api/v1/tasks/{task_id}/portal-submission`**: new, `portal_request_no`,
   `submitted_at`, `document_id`.
8. **`POST /api/v1/cases/{case_id}/resubmit`**: new; permission `cases:resubmit` in
   `MeOut.permissions`.
9. **`POST /api/v1/documents`**: accept kinds `portal_screenshot`, `cd_certificate`; publish
   the kinds as an enum.
10. **Case document download**: a signed `download_url` + `expires_in` on `CaseDocument` (or
    a `GET /api/v1/documents/{id}/url`), like `AssetDocument`.
11. **`POST /api/v1/upload-links/info`** and **`POST /api/v1/upload-links/upload`**: new,
    public; fields and answers as decided in §5.2 (M20–M22, M30): one Arabic 404 for every
    token that does not exist, "used" and "expired" only for a real token; 429 with an
    Arabic message.
12. **Resend an upload link**: decided, §5.2 (M16).
13. **`GET/PUT /api/v1/admin/tenant-contacts`**: new.
14. **`PUT /api/v1/admin/renewal-versions/{template_kind}`**: version `v5` and the 409 body
    listing what is missing (`missing[]`).
15. **Live stream**: a stage-change event on `/api/v1/cases/{case_id}/events/stream`.
16. **The additions of §5** (M1b–M31), delivered with the backend PRs listed in §5.7.

## 5. Additions (2026-12-24, owner decisions)

Found while writing the screens against PR #150 and PR #149 (the robot operator console).
They add to §1–§4 and win where they differ. `M…` numbers name each missing item for the
backend; all are additive under `/api/v1`.

**People's names everywhere:** the display name only, never an email address (assignee,
who did a stage, a console's user, outside contacts shown by role).

### 5.1 Case and stages (with backend PR 3)

| # | Field | Why |
|---|---|---|
| M1b | `CaseDetail.template_version` and `CaseItem.template_version` (integer; 5 = stages) | An explicit v5 marker. "`stages` is present" is not enough: a v5 case whose stage list came back empty must still be known as v5, to show «تعذّر عرض المراحل؛ يُعرض سجل الخطوات» with today's timeline |
| M2 | `stages[].display_no` (1–10 for a tenant without Masar) beside `no` and `key` | The number shown; the UI still addresses a stage by `key` |
| M3 | `CaseDetail.current_stage` `{no, display_no, key, name_ar, status}`; the same on the stream's `CaseStateEvent` | The summary line and the live badge without scanning `stages[]` or reloading |
| M4 | per stage: `started_at`, `finished_at`, `done_by` `{kind: person\|robot\|system, name}`, `assignee` (name), `due_at` | Who did the stage and when; who holds an open one |
| M5 | per proof item: `by` (name), `filename`, `content_type` | The proof panel's file row and its author |

### 5.2 The upload link (with the upload-link PR)

- **M30, final: the token goes in the URL fragment, `{WEB_BASE_URL}/upload#token=…`,
  replacing `?token=`.** A query string is sent to the web server and recorded in server
  and proxy logs while the token can still upload a file; a fragment never leaves the
  browser. The page reads it, removes it from the address bar with `history.replaceState`,
  keeps it in memory only and sends it only in the POST body. Page headers:
  `Referrer-Policy: no-referrer` and `Cache-Control: no-store` (a per-route override: the
  app sends `strict-origin-when-cross-origin` today, `web/src/lib/security-headers.ts`).
  The page loads no third-party resource.
- **M21, final:** one Arabic 404 for every token that does not exist. "Used" and "expired"
  are told apart only for a real token (`state`, or `ErrorOut.code` `upload_link_used` /
  `upload_link_expired`): «استُخدم هذا الرابط من قبل، وقد استُلم الملف.» / «انتهت صلاحية هذا
  الرابط. تواصل مع فريق التراخيص لإرسال رابط جديد.»
- **M16, final:** resend a link, `POST /api/v1/tasks/{task_id}/upload-links/resend`
  (licensing manager, branch scope): a new token; the old one is revoked at once; audited.
  Button «إعادة إرسال الرابط» on stage 5's document row.
- **M20:** `POST /upload-links/info` also returns `state` (`valid|used|expired`),
  `document_label_ar`, `used_at`, `max_bytes`, `accepted_types[]`, so the page hard-codes no
  limit. **The deadline the page shows is `deadline_at`, required in this answer: the case's
  portal deadline (`CaseDetail.portal_deadline_at`).** The link's own `expires_at` is never
  later than it (#150 §5: the link expires with the 5-day deadline) and is not shown; if the
  link ends earlier (revoked, resent), the page shows the `expired` state, not another date.
- **M22:** `POST /upload-links/upload` answers `{filename, size, received_at}`; refusals 404,
  413 (too large), 415 (wrong content), 429, each with an Arabic `detail` and a `code`.
- **Page states** beyond §2 stage 5: checking the link; a file of another type or over the
  limit refused before sending, the messages built from the answer's `accepted_types[]` and
  `max_bytes`, never from fixed values (with today's limits: «نوع الملف غير مقبول. ارفع ملف
  PDF أو صورة JPEG أو PNG.» / «حجم الملف أكبر من 10 ميغابايت.»); uploading with a labelled `<progress>`; network error
  with retry; a refused file leaves the link valid.

### 5.3 The deadline (with the deadline PR)

| # | Field | Why |
|---|---|---|
| M8 | `attempts[]` items also carry `submitted_at`, `end_reason` | The «المحاولات السابقة» line |
| M11 | `CaseDetail.deadline_started_at` | «بدأت المهلة في …» |
| M12 | `CaseDetail.deadline_state` `none\|running\|reminded\|escalated\|expired\|met`, `reminder_at`, `escalation_at` | The countdown's tone and text; `met` = documents attached in time, the countdown stops |
| M13 | `CaseDetail.as_of` (server time), also on the needs-action answer | The countdown counts from the server's clock, not the PC's |

### 5.4 Needs-action page and lists (with the needs-action PR)

- **M14:** each item also has `asset_id`, `asset_number`, `expiry_date`, `branch_id`,
  `branch_code`, `region_code`, `need` (enum `documents|nafath|closure_decision|approval|
  manual_portal|blocked`), `assignee` (name), `outside_contact_role`, `deadline_kind`
  (`portal|sla`), `deadline_state`, `overdue`, `can_act`.
- **M15:** filters `need`, `status`, `region`, `branch_code`, `overdue`, `assignee=me`
  (kept in the URL, like `/assets`); the server still applies the scope.
- **M18:** `GET /api/v1/assets?renewal_stage=&stage_status=` for the «المرحلة الحالية» column's
  filters.
- **M19:** `BranchGroup.stage_counts` (`needs_human`, `blocked`, per stage) on
  `GET /api/v1/dashboard/licenses`: the branch list's «تجديدات تنتظر» column and the filter
  «فروع لديها تجديد متوقف».

### 5.5 Robot consoles admin screen, `/admin/robot-consoles` (with the operator console PR)

From PR #149; not covered above. Tenant admins (`robots:manage`); same page pattern as
`/admin/robot-clients`. Columns: name and key, user (display name), connection («متصل» /
«غير متصل منذ 12 دقيقة»), UiPath Assistant, state, last heartbeat, allowed actions, open
alerts, actions «تعديل» and «إلغاء الجهاز» (confirm dialog). States: loading, empty «لا توجد
أجهزة روبوت بعد», error with retry, a failed refresh keeps the rows under a banner.

| # | Item |
|---|---|
| M23 | `GET/POST/PUT /admin/robot-consoles[/{id}]`; row `id, key, display_name_ar, user (name), actions, processes, is_active, revoked_at` |
| M24 | health: `last_seen_at`, `assistant_ok`, `state`, `running_action`, `connection` (`online\|offline`, computed by the server), `as_of` |
| M25 | `open_alerts[]` `{code, message_ar, since}` per console |
| M26 | `POST /admin/robot-consoles/{id}/revoke` → the row |
| M27 | role `robot_console` («جهاز الروبوت») |
| M28 | batch action `balady_session` in the actions enum |
| M29 | tenant pauses `{action, reason, paused_at, lifts_at}` and `POST /rpa/console/resume` (operator, `robots:run`) |
| M31 | **final:** `POST /admin/robot-consoles/{id}/activate`, admin only, audited. The device signs in again; its old session never comes back. Row action «إعادة تفعيل الجهاز» on a revoked console |

### 5.6 Web only (no backend work)

- Each status is an icon **with** its text, never colour alone: `not_started` circle,
  `running` spinner, `needs_human` hand, `done_with_proof` check, `blocked` stop sign,
  `not_applicable` dash.
- Keyboard: every action reachable in tab order; the current stage has `aria-current="step"`.
- Screen readers hear changes only (a status change, a new countdown state), never every
  refresh.
- Arabic plural forms for the countdown (يوم واحد / يومان / 3 أيام / 11 يومًا); the app has
  no plural rules today, so the first web PR adds a small `Intl.PluralRules("ar")` helper.
- The `running` spinner stops under `prefers-reduced-motion`.

### 5.7 Delivery

| Backend PR | Items |
|---|---|
| PR 3 (stages on cases) | M1b, M2, M3, M4, M5 |
| Deadline PR | M8, M11, M12, M13 |
| Needs-action PR | M14, M15, M18, M19 |
| Upload-link PR | M16, M20, M21, M22, M30 |
| Operator console PR | M23–M29, M31 |
