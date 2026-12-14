# License intake

| | |
|---|---|
| Status | backend only: certificate upload with review, versions, statuses, documents (part 1), Excel import through the API (part 2) |
| Last updated | 2026-12-13, PRs `feat/backend-license-intake` (part 1) and `feat/backend-license-import` (part 2) |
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
| `POST /api/v1/assets/{asset_id}/status` | `assets:update` on the branch | `AssetStatusChange` | `AssetStatusOut` | `active`, `suspended`, `cancelled`; a reason is required for the last two |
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
| 409 | draft already confirmed; the same number and expiry already current; `case_action` needed; a robot is working; status of an archived license | Arabic sentence saying which |
| 410 | the draft expired (24 hours) | `انتهت صلاحية هذه المسودة؛ ارفع الشهادة من جديد` |
| 413 / 415 | file over 20 MB / not PDF, JPEG, PNG, WEBP by content; import: over 5 MB / not an .xlsx by content | |
| 422 | import file refused: macro workbook (.xlsm), missing columns, over 2000 rows (3000 with blank rows), content over the unpacked budget, XML with DOCTYPE/ENTITY or not UTF-8; invalid field: unknown kind, expiry missing, year outside 2000–2100, issue after expiry, number over 64, unknown body field, missing reason | Arabic sentence per problem |
| 429 | rate limit (`RATE_LIMIT_LLM_USER`, `RATE_LIMIT_LLM_TENANT` on extract); `Retry-After` | |
| 502 / 503 | the model failed to read the file / storage unavailable | |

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
web: to be filled by the frontend session. Flow the API expects:

1. Upload screen: branch, optional kind, file → `POST /licenses/extract`.
2. Review screen: the four fields, `uncertain_fields` highlighted, the file name, and a
   banner when `supersedes` is set ("سيُؤرشَف الترخيص الحالي ..."). When
   `supersedes.open_case_id` is set and the chosen expiry is not later than
   `supersedes.expiry_date`, ask: move the case or cancel it (`case_action`).
3. Confirm → `ConfirmResult`; show `dependency_warnings` when not empty.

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
| Documents with links, scope, audit without URLs | `test_documents_of_a_license_with_short_lived_links` |
| Import preview: actions, invalid rows, nothing written; commit counts and audit; scope; ownership; changed data; all-or-nothing | `tests/test_import_api.py` |
| Import file safety: not xlsx, .xlsm, DOCTYPE, limits, formulas, formula-safe output, template, rate limit | `tests/test_import_api.py` |
| A full import and the concurrency lock on Postgres | `tests/test_license_intake_pg.py` (`-m integration`) |
| Every role on every new route; guards; audited routes | `tests/test_authz_matrix.py`, `tests/test_route_guards.py`, `tests/test_audit_api.py` |
| Migration up, down, up on SQLite and Postgres | `tests/test_migrations.py` (Postgres: `-m integration`) |

## 7. Security notes
- **IDOR / BOLA:** a draft of another user, branch scope or tenant is the same 404 as a
  missing one; so is a license outside the scope (status, documents). Access is checked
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
- The repository is public: no customer data, real license numbers, tokens, or exploitable
  detail of an unfixed weakness (report those through `SECURITY.md`).
