# License intake

| | |
|---|---|
| Status | built (backend and web): certificate upload with review, versions, statuses, documents (part 1), Excel import (part 2), web screens (`feat/web-license-intake`) |
| Last updated | 2026-12-17: the status preview in the web status card and the link to the opened case (`feat/web-status-preview`, §5); the status preview and `opened_case_id` (backend, `feat/backend-status-preview`, §3 "Status preview"); 2026-12-14: web screens (§5), checked in a browser as `licensing.manager` and `officer.ryd001`; backend 2026-12-13, PRs `feat/backend-license-intake` (part 1) and `feat/backend-license-import` (part 2) |
| Owners | backend: backend session · web: frontend session |
| Design | `docs/DESIGN.md` §2 (assets), `docs/web/FEATURE_GAPS.md` (P1 rows), `docs/DECISIONS.md` 2026-12-13 "License intake" |

## 1. Purpose and user story
Real license data gets into the platform safely.

- As a branch officer or licensing manager, I upload a certificate (Balady, Civil Defense,
  any kind), check what the model read, correct it and confirm, so that no wrong date is
  saved without a person seeing it.
- When the branch already has a license of that kind, the new one **supersedes** it: the old
  row is archived with its files and stays in the history. Nothing is deleted.
- As a licensing manager, I record that the authority suspended or cancelled a license,
  and a critical alert appears at once.
- As anyone who may read a license, I download its documents.

- As a licensing manager, I upload the Excel sheet of branches and licenses, see what
  each row would do and which rows are wrong, and then commit the valid ones.

Out of scope here: the daily robot feed of suspended / cancelled licenses (P2), editing a
license by hand.

## 2. Roles

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| `admin` | `*:*`, `license_drafts:manage`, `imports:manage` | everything in the tenant | all of the below; confirm another user's draft; see or commit another user's import |
| `licensing_manager` | `assets:read`, `assets:create`, `assets:update`, `imports:create`, `cases:read` | licenses and documents in the grant's scope | upload and confirm, also when the replaced license has a running case; set a status |
| `branch_officer` | `assets:read`, `assets:create`, `cases:read` | the same, on their branch | upload and confirm; **not** when the replaced license has a running case (403: that closes or moves the case), **not** set a status (403) |
| every other role with `assets:read` | `assets:read` (+ `cases:read`) | licenses, history, documents and links in scope | nothing that changes data (403) |

## 3. API endpoints

| Method and path | Guard | Request (params / body schema) | Response schema | Notes |
|---|---|---|---|---|
| `POST /api/v1/licenses/extract` | `assets:create` on the branch | multipart: `branch_code`, `file`, optional `kind` | `LicenseDraftOut` (201) | PDF/JPEG/PNG/WEBP by content, 20 MB. Stores the file, reads it, creates **no** license. LLM rate limit |
| `GET /api/v1/licenses/drafts/{draft_id}` | `assets:create`, owner or tenant-wide admin | path | `LicenseDraftOut` | re-read during review |
| `POST /api/v1/licenses/drafts/{draft_id}/confirm` | same | `DraftConfirm` | `ConfirmResult` (201) | creates the license, archives the old one, links the file; one transaction |
| `POST /api/v1/assets/{asset_id}/status` | `assets:update` on the branch | `AssetStatusChange` | `AssetStatusOut` | `active`, `suspended`, `cancelled`; a reason is required for the last two. New (additive): `opened_case_id`, the case the change opened, or null |
| `GET /api/v1/assets/{asset_id}/status-preview?status=` | `assets:update` on the branch | query `status`: `active`, `suspended`, `cancelled` | `StatusPreviewOut` | what the change would do; the same refusals as the change (404 / 403 / 422 bad status / 409 `asset_archived`), but the reason is required by the change only; writes nothing, not audited |
| `GET /api/v1/assets/{asset_id}` | `assets:read` on the branch | path | `AssetItem` | one license, current or archived, exactly as the list row; 404 outside the caller's branches or tenant |
| `GET /api/v1/assets/{asset_id}/documents` | `assets:read` on the branch | path | `AssetDocument[]` | presigned links, 5 minutes; case files only with `cases:read` |
| `GET /api/v1/assets` | `assets:read` | new query `include_archived` (default false) | `AssetItem[]`: new `superseded_at`, `superseded_by_id`, `status_reason` | history of a branch and kind: `branch_code` + `kind` + `include_archived=true` |
| `GET /api/v1/dashboard/summary` | `assets:read` | | `DashboardSummary`: new `suspended`, `cancelled` | archived licenses are not counted |
| `POST /api/v1/licenses/upload` | `assets:create` | unchanged | unchanged | **deprecated**; still works for a branch's first license of a kind. It never archives (nobody reviews its fields): 409 when a current license of the kind exists. Same field rules as confirm |
| `GET /api/v1/imports/licenses/template` | `imports:create` | | `.xlsx` file | the header row the import expects |
| `POST /api/v1/imports/licenses` | `imports:create` | multipart: `file` (.xlsx, 5 MB, 2000 rows) | `ImportPreview` (201) | parses and plans; writes **no** license or branch. Own rate limit (`RATE_LIMIT_IMPORT`) |
| `GET /api/v1/imports/{import_id}` | `imports:create`, owner or tenant-wide admin | path | `ImportPreview` | re-read the preview |
| `POST /api/v1/imports/{import_id}/commit` | same | path | `ImportResult` | writes the valid rows in one transaction: all or none |

**Excel import.** Columns (first sheet, row 1): `كود الفرع`, `اسم الفرع`, `المدينة`,
`نوع الترخيص`, `رقم الترخيص`, `تاريخ الانتهاء`. Each `ImportRow` is valid or not, with Arabic
`reasons`, and says what the commit does: `new_license`, `supersede` (same rule as the
upload) or `unchanged` (same number and expiry as the current license), plus `new_branch`.

| A row is invalid when | |
|---|---|
| its branch is missing or outside the caller's scope | the same reason for both; creating a branch needs a tenant-wide grant |
| the type is unknown, the expiry is missing or unreadable, a field breaks the field rules | same rules as confirm |
| a cell holds a formula, or more than 200 characters | formulas are never evaluated and their cached values never trusted |
| the same branch and kind appears twice in the file | |
| the license it replaces has a running case and the new expiry is not later, or the caller lacks `assets:update` there | use the certificate upload |

Commit computes the plan again; if any row would now do something else (data or
permissions changed since the preview) it answers 409 and writes nothing. A failure while
writing rolls everything back. An import expires after 24 hours and can be committed once.

**The running case of the license being replaced** (`app/services/supersede.py`):

| Situation | What happens |
|---|---|
| new expiry date is **later** than the old one | the case is closed (`closed`, open tasks cancelled): the renewal happened outside the platform |
| new expiry date is not later | confirm needs `case_action`: `transfer` (the case continues on the new license) or `cancel`. Without it: 409, nothing saved |
| a robot run of the case is queued, ready or running | 409, nothing saved: retry when it ends |

`LicenseDraftOut.supersedes.case_rule` tells the screen which row applies for the
extracted date; the rule is evaluated again at confirm with the confirmed date.

**Errors**

| Status | When | `detail` |
|---|---|---|
| 400 | empty file | `الملف فارغ` |
| 401 | no, bad or expired token | |
| 403 | the role lacks the action on that branch; confirm would end or move a running case and the caller lacks `assets:update`; suspended account | `غير مسموح لك ...` / `... هذا الإجراء لمدير التراخيص.` |
| 404 | branch, draft or license missing, another user's draft, outside the branch scope or tenant | `هذه المسودة غير موجودة` / `هذا الترخيص غير موجود` / `هذا الفرع غير موجود` |
| 409 | the same number and expiry already current; `case_action` needed; a robot is working; status of an archived license | Arabic sentence saying which |
| 410 | the draft expired (24 hours) | `انتهت صلاحية هذه المسودة؛ ارفع الشهادة من جديد` |

**Codes.** The 409 and 410 answers a screen branches on carry a stable `code` next to the
Arabic sentence: `{"detail": "<Arabic>", "code": "<code>"}` (`ErrorOut.code`,
`api/errors.py` `ERROR_CODES`). Branch on the code, show the sentence. Codes are only ever
added; other errors keep `{"detail"}` alone.

**Idempotent confirm and commit.** A client that lost the answer asks again:
`POST /licenses/drafts/{id}/confirm` on a draft that is already confirmed changes nothing
and answers **200** (not 201) with the saved `ConfirmResult`, whatever the body says;
`GET /licenses/drafts/{id}` of a confirmed draft answers with `confirmed_at` and `result`
(and `supersedes: null`), also after the 24 hours. `POST /imports/{id}/commit` on a committed
import answers 200 with the `ImportResult` of its one commit. Nothing is written or audited
the second time; the ownership rule is unchanged (404 for anyone else).

| `code` | Status | Route | Meaning |
|---|---|---|---|
| `case_decision_required` | 409 | confirm | send `case_action` (`transfer` / `cancel`) |
| `case_robot_busy` | 409 | confirm, import commit | a robot is working on the old license's case; retry later |
| `several_running_cases` | 409 | confirm, import commit | more than one running case on the old licenses |
| `other_case_running` | 409 | confirm, import commit | a suspension-lift or reissue case runs on the old license; finish it first |
| `license_unchanged` | 409 | confirm | same number and expiry as the current license |
| `draft_expired` | 410 | draft read, confirm | back to step 1 |
| `import_already_committed` | 409 | reading the preview (`GET /imports/{id}`) of a committed import | |
| `import_changed` | 409 | import commit | data or permissions changed since the preview |
| `import_expired` | 410 | import commit | back to the file step |
| `asset_archived` | 409 | status change and its preview | the license has a newer version |
| 413 / 415 | file over 20 MB / not PDF, JPEG, PNG, WEBP by content; import: over 5 MB / not an .xlsx by content | |
| 422 | import file refused: macro workbook (.xlsm), missing columns, over 2000 rows (3000 with blank rows), content over the unpacked budget, XML with DOCTYPE/ENTITY or not UTF-8; invalid field: unknown kind, expiry missing, year outside 2000–2100, issue after expiry, number over 64, unknown body field, missing reason | Arabic sentence per problem |
| 429 | rate limit (`RATE_LIMIT_LLM_USER`, `RATE_LIMIT_LLM_TENANT` on extract); `Retry-After` | |
| 502 / 503 | the model failed to read the file / storage unavailable | |

### Status preview

Before the status panel sends `POST /assets/{id}/status`, it can show what will happen.
`app/services/status_plan.py::plan_for_status` makes the plan and writes nothing;
`case_opening.open_for_status` opens the case from that same plan, so the preview and the
change cannot differ (`test_the_preview_is_the_case_that_opens`). The one refusal the
preview cannot give is the missing reason for suspended and cancelled: it has no reason, so
a preview of 200 can still be followed by a 422 on the change.

`StatusPreviewOut`:

| Field | Meaning |
|---|---|
| `opens_case` | the admin's link for this kind and situation is enabled, the branch is active, and no case of this situation runs |
| `template_key`, `template_label` | the template that opens (Arabic label), else null |
| `steps[]` | `seq`, `type` (`robot`, `human`, `approval`, `agent_check`), `label` (Arabic), `robot_name` (the active robot of the tenant that serves the step, else null), `human_fallback` (a robot step with no active robot: the engine skips it and the person's step does the work) |
| `running_case` | a running case of the license: the one of the same situation first, else (back to `active`) the one of the situation it leaves, else the first; `id`, `template_label`, `what_happens` (Arabic: stays and no new case / keeps running and the new case opens beside it / keeps running, the status change does not end it) |
| `note` | one Arabic sentence: the alert and the case that opens; «لن تُفتح حالة؛ يصدر تنبيه حرج فقط» (link disabled); inactive branch; a case of the same situation runs; back to active; the same status (nothing changes) |

Robots are read inside the tenant only. No robot id, account key, process name or workflow
id is in the answer.

## 4. Data touched
Migration `0017_license_intake` (with downgrade; it refuses to drop documents that have no
case).

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `license_drafts` (new) | write on extract, confirm | `tenant_id`, `created_by`, `branch_id` | `license_draft.create` |
| `assets` (+ `superseded_by_id`, `superseded_at`, `status_reason`; statuses `suspended`, `cancelled`) | insert on confirm; old row marked | `tenant_id`, branch scope | `asset.create`, `asset.supersede`, `asset.status` |
| `documents` (+ `asset_id`; `case_id` optional) | insert on confirm; read for links | `tenant_id`, through the asset or its cases | `document.links` (ids only) |
| `cases`, `tasks` | closed / cancelled / moved by supersede | through the asset | `case.close`, `case.cancel`, `case.transfer` (reason `superseded`) |
| `alerts` | insert on suspend / cancel | `tenant_id` | (the `asset.status` row) |
| `license_imports` (new, migration `0018`) | write on preview, commit | `tenant_id`, `created_by` | `asset.import_preview` (counts), `asset.import` (counts) |
| `branches` | insert on commit (tenant-wide grant only) | `tenant_id` | `branch.create` |
| S3 | `<tenant>/license-intake/<random>.<ext>` | key made by the server | |

Archived is a **field, not a status**: `superseded_at` is set and `status` keeps the last
state the license had. Archived rows are left out of the daily check, case opening, lists
and counts; `include_archived=true` shows them. A cancelled license opens no renewal case;
a suspended one still does. Case events are emitted for the live panel when a case changes.

## 5. UI screens and states
Built by the frontend session (`feat/web-license-intake`). Every answer is checked against
the generated Zod schemas and every form is validated before sending
(`web/src/schemas/forms.ts`, [`web-validation.md`](web-validation.md)); the API stays the
authority. What a role sees comes from `can()` on `GET /me` permissions; hiding is
convenience only.

| Route | Needs | Files |
|---|---|---|
| `/assets` (list) | `assets:read` | `web/src/app/assets/page.tsx`, `filter-controls.tsx` |
| `/assets/upload` | `assets:create` | `web/src/app/assets/upload/` |
| `/assets/import` | `imports:create` | `web/src/app/assets/import/` |
| `/assets/{id}?branch=…&kind=…` | `assets:read` | `web/src/app/assets/[id]/` |

**List.** Buttons «رفع شهادة» (`assets:create`) and «استيراد من Excel» (`imports:create`).
The number links to the license page. Status is a coloured badge, the same everywhere
(`web/src/lib/asset-status.ts`): نشط green, قيد التجديد teal, منتهية yellow, **موقوفة orange,
ملغاة red**, an unknown status grey with the API's own text. A status filter was added.

**Upload a certificate** (`/assets/upload`):
1. Branch (the list is `GET /branches`, already limited to the user's scope), kind (the
   kinds of `GET /asset-kinds`, or «يُحدَّد تلقائيًا من الشهادة») and the file →
   `POST /licenses/extract`. The address becomes `?draft={id}`; a reload reads the draft
   again (`GET /licenses/drafts/{id}`).
2. Review: kind, number, issue date, expiry date, all editable. Fields in
   `uncertain_fields` have an orange frame and «غير مؤكد: راجع هذا الحقل». When `supersedes`
   is set, a notice «سيُؤرشَف الترخيص الحالي» compares current and new (number, expiry) and,
   if the old license has a running case, says whether the case will be closed (new expiry
   later) or a choice will be asked.
3. «تأكيد وحفظ الترخيص» → `POST /licenses/drafts/{id}/confirm`. The dialog «نقل الحالة أو
   إلغاؤها» (transfer / cancel) opens **before** sending when the old license has a running
   case and the typed expiry is not later than the old one (the rule of
   `app/services/supersede.py`), and also when the API answers 409 to a confirm sent without
   `case_action` for such a license; the choice is sent as `case_action`.
4. Result: what was saved, «أُرشف الترخيص السابق» when one was archived, the
   `dependency_warnings` as a list, links to the license page and to another upload.

**Excel import** (`/assets/import`): «تنزيل القالب» (`GET /imports/licenses/template`, sent
with the user's token and saved as a file) → pick an .xlsx → «معاينة الملف»
(`POST /imports/licenses`) → counts (rows, valid, invalid, new licenses, superseded,
unchanged, new branches) and the rows table: what a valid row does, the API's Arabic
reasons for an invalid one, a «فرع جديد» mark. Filter (all, valid, invalid, each action, new
branch; starts on «غير الصالحة» when there are any) and pages of 25. «اعتماد الصفوف
الصالحة (n)» → `POST /imports/{id}/commit` → the counts of the result.

**License page** (`/assets/{id}`): kind, status badge, days left, number, branch, dates; a
red notice with the reason when suspended or cancelled; «مؤرشف» with a link to the newer
version when archived; a link to the running case (`cases:read`).
- «تغيير وضع الترخيص» (`assets:update`, not for an archived version): نشط / موقوف / ملغى;
  a reason is required for the last two (500 characters) → `POST /assets/{id}/status`.
  - Under the form, «ما الذي سيحدث عند الحفظ» (`web/src/app/assets/[id]/status-preview.tsx`,
    `web/src/lib/status-preview.ts`): `GET /assets/{id}/status-preview?status=` for the chosen
    status, asked without the reason. A case opens: «سيتم فتح حالة «template_label»» and the
    steps in `seq` order, each with an icon for its type (robot, person, approval, automatic
    check), its label and the robot's name, or «لا يوجد روبوت مربوط؛ ستُسند لموظف» when
    `human_fallback`. A running case: its `what_happens`. No case: the `note`. «نشط» or the
    current status: the note only, never steps. While it loads: «جارٍ تحميل معاينة التغيير…»;
    if it fails: the reason and «يمكنك الحفظ مع ذلك» (the preview is information only; the save
    button never waits for it). A 422 on save is shown as the server wrote it.
  - After the save: when `opened_case_id` is set, «تم فتح الحالة» with a link to `/cases/{id}`.
- «المستندات»: `GET /assets/{id}/documents`. The list is kept **without** its links; «تنزيل»
  asks the API again at the click and opens the new link in a new tab cut off from the page
  (`opener = null`). A link is never stored, cached or put in the page.
- «الإصدارات»: `GET /assets?branch_code&kind&include_archived=true`, the current version
  first, each with its status, expiry and archive time, and a link to its own page.

**Case page.** Under the case header: a link «عرض الترخيص», and a red line with the status
and reason when the case's license is suspended or cancelled (`assets:read`). The dashboard
shows one line with the suspended and cancelled counts when either is above zero.

| State | What the user sees |
|---|---|
| Missing permission for the page | the shared «ليست لديك صلاحية لعرض هذه الصفحة» (page guard and the page itself) |
| File of another type, over the limit (20 MB certificate, 5 MB sheet), empty; no branch | the message under the field; **no request** |
| Extract running | «جارٍ قراءة الشهادة… قد يستغرق ذلك دقيقة.», fields disabled |
| Review: no expiry, year outside 2000–2100, issue after expiry, number over 64, no kind | the message under the field; the confirm button is disabled; no request |
| `case_decision_required` on confirm | the dialog «نقل الحالة أو إلغاؤها» with the API's sentence; the choice is resent as `case_action` |
| Another 409 on confirm (`license_unchanged`, `case_robot_busy`, `several_running_cases`, `other_case_running`) | the API's Arabic sentence above the form; the fields stay as typed |
| `draft_expired` on reading or confirming a draft | «انتهت صلاحية هذه المسودة. ارفع الشهادة من جديد.» and step 1 |
| 403 / 404 / 413 / 415 / 422 / 429 / 502 / 503 | the API's Arabic `detail` above the form (429 with the wait time) |
| Import preview with invalid rows | counts with «غير صالحة» in red, the notice, the table filtered to them |
| No valid row | the commit button is disabled («لا توجد صفوف صالحة للحفظ.») |
| `import_changed` on commit | «تغيّرت البيانات منذ المعاينة، فلم يُحفظ شيء. ارفع الملف من جديد…» and back to the file step |
| `import_expired` on commit | «انتهت صلاحية المعاينة. ارفع الملف من جديد.» and back to the file step |
| Another 409 on commit (`case_robot_busy`, …) | the API's sentence; the preview stays, so the commit can be tried again |
| A confirm or commit asked again (lost answer, retry) | the API answers 200 with the saved result, shown like the first time; a reload of a confirmed draft's address shows its result |
| License not found, outside the scope, or a link without branch and kind | «هذا الترخيص غير موجود.» (no retry button) |
| Status change without a reason | the hint under the field; the save button is disabled |
| Documents request failed | the message in the panel with «إعادة المحاولة»; the rest of the page works |
| No documents / no earlier version | «لا توجد مستندات لهذا الترخيص.» / «لا توجد إصدارات سابقة لهذا الترخيص.» |
| Download link could not be had | «تعذّر الحصول على رابط التنزيل…» under the file; the opened tab is closed |
| Answer not matching the contract | the error state of [`web-validation.md`](web-validation.md) |

The old one-step upload (`POST /licenses/upload`, deprecated) was never called by the web
and is not in the web's route table: nothing to replace.

**Browser check (2026-12-14).** Local stack, production build, `LLM_PROVIDER=fake` (the
offline reader: no model was called), invented data only (a test branch `TST-901`, numbers
`TEST-IMP-…` and `FAKE-0001`, a drawn "certificate"). Screenshots in `license-intake/`:
- `licensing.manager`: list with both buttons (`01`); a .csv refused with no request (`02`);
  preview with four invalid rows and their reasons (`03`); commit result (`04`); upload
  validation with no request (`05`); review with uncertain fields and the replace notice
  for a license with a running case (`06`, the uncertain marks were added to the answer in
  the browser: the offline reader marks none); confirm result with «أُرشف الترخيص السابق»
  (`07`); the case dialog, opened before anything was sent, then left without confirming
  (`08`); status change needing a reason (`09`); the suspended license with its document
  and versions (`10`); an archived version (`11`); the list filtered to موقوفة (`12`); a
  commit answered 409 (forced in the browser) (`17`). Two clicks on «تنزيل» made two
  requests and opened two signed links on the storage host; no link is in the page.
- Error codes and repeated saves (2026-12-15, `fix/web-error-codes`, `licensing.manager`):
  a confirm answered 409 with `case_decision_required` opens the case dialog with the API's
  sentence (`18`); the same status with `case_robot_busy` shows only the sentence; reopening a
  confirmed draft's address shows its saved result (`19`); a commit refused with another code
  keeps the preview (`20`; also the real `other_case_running` of the test branch); a commit
  whose answer was lost (forced 502 after the server saved) answered 200 with the saved
  result on the retry (`21`). Codes in `18` and `20` were set in the browser.
- `officer.ryd001`: only «رفع شهادة» on the list; `/assets/import` shows the no-permission
  page (`13`); the branch list holds only the officer's two branches (`14`); the test
  branch's license by its link is «غير موجود»; the officer's own license page has no status
  panel (`15`). Case page with a cancelled license (status forced in the browser) (`16`).

**Browser check of the status preview (2026-12-17).** Local stack, invented demo data, as
`licensing.manager`. On the real API: «نشط» shows «لن تُفتح حالة ولن يصدر تنبيه؛ يعود الترخيص
نشطًا»; «موقوف» / «ملغى» show «لن تُفتح حالة؛ يصدر تنبيه حرج فقط» (no link enabled in the demo
data), and on a license with a running renewal also «الحالة الجارية: تستمر هذه الحالة كما هي…».
No demo status opens a case, so that answer, the failure and the save were mocked in the browser
(nothing written): five steps in order with their icons, the robot's name and the person fallback
(`22`); a 500 shows the reason and the save stays enabled (`23`); a save answered with
`opened_case_id` 41 shows «تم فتح الحالة» and links to `/cases/41` (`24`). Console: only the
two mocked 500s.

## 6. Tests that prove it

| What | Test |
|---|---|
| Extract stores the file under a random key and creates nothing; content sniffing; size; failed reading keeps nothing | `tests/test_license_intake.py` |
| Draft ownership, tenant-wide admin, another tenant, expiry, lost branch access | `tests/test_license_intake.py::test_a_draft_*` |
| The old one-step upload never archives | `test_the_old_one_step_upload_works_but_never_archives` |
| Confirm validation, duplicate, document link, audit | `tests/test_license_intake.py::test_confirm_*`, `test_the_same_license_twice_is_refused` |
| Civil Defense through the same flow; the dependency rule re-evaluated | `test_civil_defense_uses_the_same_flow_and_the_rule_is_checked_again` |
| One current license per branch and kind, history kept, nothing deleted | `tests/test_asset_versions.py::test_one_current_license_*` |
| The running case: close, decision needed, transfer, cancel, robot busy | `tests/test_asset_versions.py` |
| Archived rows leave checks, cases, lists, counts | `test_archived_licenses_leave_checks_lists_and_counts`, `test_the_asset_list_shows_history_only_when_asked` |
| Suspended / cancelled: alert at once, daily repeat, scope, roles | `test_suspending_a_license_*`, `test_status_change_rules_and_scope` |
| Status preview: active robot, no robot (person fallback), link disabled (alert only), running renewal and running case of the same situation, preview equals the opened case, 403 / out of scope / other tenant / archived, writes nothing | `tests/test_status_preview.py` |
| Documents with links, scope, audit without URLs | `test_documents_of_a_license_with_short_lived_links` |
| Import preview: actions, invalid rows, nothing written; commit counts and audit; scope; ownership; changed data; all-or-nothing | `tests/test_import_api.py` |
| Import file safety: not xlsx, .xlsm, DOCTYPE, limits, formulas, formula-safe output, template, rate limit | `tests/test_import_api.py` |
| A full import and the concurrency lock on Postgres | `tests/test_license_intake_pg.py` (`-m integration`) |
| Every role on every new route; guards; audited routes | `tests/test_authz_matrix.py`, `tests/test_route_guards.py`, `tests/test_audit_api.py` |
| Migration up, down, up on SQLite and Postgres | `tests/test_migrations.py` (Postgres: `-m integration`) |
| Web: file and field rules send nothing when invalid; the case question; trimmed bodies; status reason; documents kept without links and asked again per click; versions query; status colours and labels; pages by permission | `web/src/lib/license-intake.test.ts` |
| Web: the status preview (a case opens with ordered steps and the person fallback; a running case; the note; «نشط» or the same status show the note only), asked without a reason; a failed preview; the link to the opened case after the save; a 422 on save shown as written | `web/src/lib/status-preview.test.ts` |
| Web: sheet rules; preview checked against the contract; 409 / 410 on commit; template download with the token; row filters and paging | `web/src/lib/license-import.test.ts` |

## 7. Security notes
- **IDOR / BOLA:** a draft of another user, branch scope or tenant is the same 404 as a
  missing one; so is a license outside the scope (status, its preview, documents). Access is checked
  again at confirm, not only at upload.
- **Uploads:** the type comes from the first bytes, never the name or the declared content
  type; 20 MB; the S3 key is made by the server from 24 random bytes, the uploaded file
  name is only kept for display.
- **Ending a case** through a new license needs `assets:update` on the branch, not only
  `assets:create` (`test_replacing_a_license_with_a_running_case_is_the_managers`).
- **Excel:** only .xlsx by content; refused before a cell is read: macro workbooks, more
  than 200 parts, a part over 8 MB or 20 MB unpacked in total, any part that is XML with
  DOCTYPE/ENTITY or not UTF-8. Reading visits at most 3000 rows and 50 columns whatever the
  sheet claims; openpyxl in read-only mode; formulas (array formulas too) refused; the uploaded workbook is not stored, only its parsed text rows. Branch and
  tenant never come from the file without the scope check on every row. Sheets the
  platform writes prefix `= + - @` cells with a quote (formula injection).
- **Rate limits:** the import upload has its own limit (`RATE_LIMIT_IMPORT`, 10/minute); extract counts against the LLM limits (per user and per tenant).
- **Logs and audit:** no file content, extracted value, model reply or presigned URL is
  logged or written to `audit_log`; `document.links` keeps document ids.
- **Download links** are presigned S3 URLs valid for 5 minutes: anyone holding one can use
  it until it expires.

## 8. Known limits and follow-ups
- The CLI `python cli.py import` writes through the same plan as the API import
  (`app/services/import_cli.py`): same file checks and field rules, a new version that
  archives the old one, an expiry never changed in place. It has no preview step and acts
  for the whole tenant (the operator on the server).
- An import does not set the issue date (the template has no such column) and does not
  rename existing branches.
- Previews are working data: a new upload removes the tenant's expired uncommitted previews
  and keeps the uploader's newest five; a committed import keeps its plan and counts, not
  the parsed cells.
- XML is checked twice: the reader refuses DOCTYPE/ENTITY and non-UTF-8 parts itself, and
  `defusedxml` (a declared dependency) is the parser openpyxl uses; without it the reader
  refuses to open a workbook.
- **Cleanup** (`python cli.py intake-cleanup`, run daily by the host's scheduler, like
  `check`; not a Temporal schedule, so it does not depend on the worker): the file of a
  draft that was never confirmed is deleted from S3, and the cells of a preview that was
  never committed are emptied, `INTAKE_CLEANUP_DAYS` (default 7) after they expired. The
  rows stay, marked `file_deleted_at` / `purged_at`. A confirmed draft's file is the
  license's certificate and is never touched. One `license_intake.cleanup` audit row per
  tenant and run, counts only; a file the store refuses to delete is tried again next run.
- A model failure stops the upload: there is no "enter the fields by hand" path yet.
- Versions are per branch and kind (owner, 2026-12-14: a branch has one signboard license):
  a second license of a kind archives the first. Kind `other` is the exception: it holds
  different documents of a branch, so confirm archives only the document named in
  `supersedes_asset_id` (a current `other` document of the same branch; 404 otherwise), or
  nothing. The field is refused (422) for every other kind. An Excel import never replaces
  an `other` document.
- No database constraint enforces "one current license per branch and kind" (data from
  before this feature can hold several); the service locks the branch row while saving.
- Suspending or cancelling a license does not touch its running case; the manager decides.
- Web: a license's page still finds the license among the versions of its branch and kind
  (the link carries both; up to 1000 rows are read); moving it to `GET /assets/{id}` (#95)
  is a follow-up. A kind without versions (`other`) shows no version list. The case page
  reads the same list to show the license status (`CaseDetail` has none).
- Web: screens branch on the refusal `code` only (`ApiError.code`, `web/src/lib/api.ts`);
  the Arabic sentence is shown, never compared.
- Web: `GET /imports/{id}` is not used: a reload of the import page starts again from the
  file (the preview is cheap to redo). No screen lists a user's earlier imports.
- Web: the kind of the file is the browser's (`File.type`, the `.xlsx` ending); the API
  decides by content.
- The repository is public: no customer data, real license numbers, tokens, or exploitable
  detail of an unfixed weakness (report those through `SECURITY.md`).
