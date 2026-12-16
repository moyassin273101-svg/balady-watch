# Branches (create, edit, deactivate) and the master sheet import

| | |
|---|---|
| Status | backend only; the branch screen and the import screen are not built |
| Last updated | 2026-12-16, `feat/backend-import-hardening` |
| Owners | backend: backend session · web: frontend session |
| Design | P4 (branches API); owner 2026-12-15: no delete, scoped, audited; the owner's file is ONE master sheet (one row per branch with all its licenses); `docs/DECISIONS.md` |

## 1. Purpose and user story
- As a licensing manager, I add, rename and close (deactivate) the branches I am responsible
  for, so that licenses and cases always hang on the right branch.
- As the owner, I import the company's master sheet (preview, then commit): branches and
  all their licenses at once. **The real file is uploaded through the screen, never
  committed: the repository is public. Tests use fake codes (`TST-...`).**

Out of scope: deleting a branch (never), changing a branch code (never), creating regions.

## 2. Roles

| Role | Permissions used | May do |
|---|---|---|
| admin, licensing manager with a tenant-wide grant | `branches:manage`, `imports:create` | everything, every region; also a branch without a region |
| licensing manager, region grant | `branches:manage`, `imports:create` | create in their region; edit / deactivate the branches of their region; move a branch only within their regions; import rows of their region |
| licensing manager, branch grant | `branches:manage` | edit / deactivate their branch; no create |
| every other role | `branches:read` | read (`GET /branches`, `/branches/details`, `/branches/{id}`) in their scope |

## 3. API endpoints

| Method and path | Guard | Body / params | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/branches` | `branches:read` | — | `BranchOut[]` | unchanged shape; now **active branches only** |
| `GET /api/v1/branches/details` | `branches:read` | `include_inactive` (default true) | `BranchDetail[]` | the branch screen: region, state, attributes |
| `GET /api/v1/branches/{id}` | `branches:read` | — | `BranchDetail` | 404 outside the scope |
| `POST /api/v1/branches` | `branches:manage` | `BranchCreate` | `BranchDetail` 201 | unknown fields refused |
| `PATCH /api/v1/branches/{id}` | `branches:manage` | `BranchPatch` (name, city, municipality, region_id, is_active) | `BranchDetail` | only the fields sent; the code never changes; no DELETE |
| `GET /api/v1/imports/master/template` | `imports:create` | — | .xlsx | the header row |
| `POST /api/v1/imports/master` | `imports:create` | multipart `file` | `MasterImportPreview` 201 | nothing written |
| `GET /api/v1/imports/master/{id}` | `imports:create` | — | `MasterImportPreview` | the caller's own (admin: any) |
| `POST /api/v1/imports/master/{id}/commit` | `imports:create` | — | `MasterImportResult` | all or nothing; idempotent |

**Errors**

| Status | `code` | When |
|---|---|---|
| 403 | — | outside the caller's region (create, move), branch grant creating, missing permission |
| 404 | — | the branch is missing or outside the scope; another user's import; a license import id on the master routes and the reverse |
| 409 | `branch_code_taken` | the code exists (also an inactive branch: codes are never reused) |
| 409 | `branch_has_running_cases` | deactivating a branch with a running case |
| 409 | `branch_inactive` | uploading or confirming a certificate for a deactivated branch |
| 409 | `import_changed` / 410 `import_expired` | as the license import |
| 422 | — | validation, unknown region (also another tenant's), unknown field, a required column missing |

## 4. Data touched
- `branches.is_active`, `branches.attributes` (JSON), `assets.notes` (migration 0021).
- `license_imports.kind` (`licenses` | `master`): the master import reuses the table, the
  preview limit per user (counted per kind) and the intake cleanup.
- `audit_log`: `branch.create`, `branch.update` (before/after), `asset.create`,
  `asset.supersede`, `master_sheet.preview` (counts), `master_sheet.import` (counts).
- New asset kinds (no workflow yet): `ad_board_permit` «تصريح لوحة إعلانية»,
  `work_permit_24h` «تصريح عمل 24 ساعة», `cleaning_contract` «عقد نظافة».

**The master sheet** (`app/services/master_sheet.py`, one place to change). Headers are
matched exactly after trimming spaces and newlines; only «كود مايكروسوفت» and «الاسم - جديد»
are required, a missing optional column is listed in `missing_columns`. Same file safety as
the license import (.xlsx only, no macros, no formulas, size and row limits, defusedxml).

| Part | Columns |
|---|---|
| Branch | كود مايكروسوفت (key), الاسم - جديد, البلدية, المدينة, المنطقة (code or name of an existing region) |
| Branch attributes | تاريخ إفتتاح المعرض, حالة المعرض, مساحة المعرض بالرخصة, المساحة لدى العقود, السجلات, تصنيف الرخصة, مقاس اللوحات |
| Balady | رقم الرخصة, تاريخ انتهاء الرخصة-ميلادي, تاريخ انتهاءالهجري, تاريخ تجديد الرخصة (issue date), حالة الرخصة, مشاكل الرخص (notes) |
| Civil Defense | رقم تصريح الدفاع المدني, تاريخ الانتهاء تصريح الدفاع المدني ميلادي / هجري, ملاحظات الدفاع المدني |
| Ad board permit | تاريخ انتهاء البوستر |
| 24h work permit | تاريخ انتهاء تصريح العمل 24 ساعه |
| Cleaning contract | رقم عقد النظافة, تاريخ انتهاء عقد النظافة |
| Ignored | المدة المتبقية للرخصة, نقل تصريح الدفاع المدني الي السجل الرئيسي, any other column |

**Rules.**
- Branch part: create (name required), update the filled cells that differ (an empty
  cell keeps the value; attributes are merged), or unchanged. Refused rows: empty or
  duplicate code, unknown region, outside the caller's `branches:manage` scope (checked
  before the cells are compared, so the answer says nothing about the branch's values;
  codes are unique in the tenant, so a manager can still learn that a code exists, also
  from POST's 409). An inactive branch is updated but not reactivated. An unreadable
  opening date is a warning and is not stored.
- Each license: `skip` when its number (where the sheet has one) or its Gregorian date is
  empty (only that license, not the row); `invalid` with reasons (bad date, unknown status,
  inactive branch, the license import's rules); otherwise `new_license`, `supersede` or
  `unchanged` with the license import's supersede rule.
- Commit (all or nothing): the existing branch rows of the rows valid at preview are locked
  (`FOR UPDATE`; a code taken meanwhile by another request is 409 `import_changed` too),
  region grants are read again on them (`access.rescoped`: a branch moved out of a
  manager's region since the request began is out of scope) and the plan is computed again. 409 `import_changed`, with
  nothing written, when a row's actions differ, a value its update overwrites changed since
  the preview (per field; per key for attributes; a field the row does not change may
  change), or a supersede would archive other licenses than the preview showed. The
  `PATCH` checks a region grant the same way on the locked row (404 when it moved out).
- Gregorian date wins. A Hijri date that does not match it (± 1 day) is a warning; a Hijri
  date alone is not used (warning; the preview's `notices` says «تم تخطي N رخصة لأن تاريخها
  هجري فقط» and `counts.licenses_hijri_only` gives N). The check uses the tabular Islamic calendar
  (`app/hijri.py`), which can differ from Umm al-Qura by a day.
- حالة الرخصة on a new license: سارية → active; موقوفة / ملغية → suspended / cancelled with
  what POST /assets/{id}/status does (critical alert, the linked case if enabled, the notes
  as the reason); منتهية is not stored, the date decides (a warning when the date has not
  passed). On an unchanged license a different status is a warning, not applied (use the
  license page).

**A deactivated branch:** hidden from `GET /branches`; no case opens for its licenses; no
certificate upload, license import row or master sheet license for it. Its licenses, cases
and documents stay.

## 5. UI screens and states (spec for the frontend session)
- «الفروع»: table from `/branches/details`; add / edit dialog; «إيقاف الفرع» / «إعادة
  التفعيل». Show the 409 `detail` (running cases).
- «استيراد الملف الرئيسي»: template, upload, preview (per row: branch action, one chip per
  license with its action, reasons and warnings; `missing_columns` above the table), commit,
  result counts.
- Hide the actions without the permission (the API refuses on its own).

## 6. Tests that prove it
`tests/test_branches.py` (scope per grant type, validation, audit, deactivation rules);
`tests/test_master_import.py` (Hijri check, preview/commit, skip vs invalid, supersede,
scope, changed/expired/foreign imports, kinds not mixed, file checks);
`tests/test_import_hardening.py` (a stale preview: changed value, replaced license; a field
outside the plan; a branch moved out of the region under the lock, for the import and the
PATCH; branch and global grants unchanged; a duplicate code saved meanwhile is 409; a name
of spaces is 422); the route matrix,
audit route list and error documentation tests.

## 7. Security notes
- Rule 3: every route has `require()`; out of scope is 404; region checks on create and move;
  each sheet row is checked against the caller's scope, again at commit on the locked rows
  with the region grants read again (CWE-863/367); the same for the branch PATCH.
- Rule 1: Pydantic limits, `extra="forbid"`, the license import's Excel safety.
- Rule 10: every change audited with before/after.
- Public repository: no real branch, license or CR data in tests, fixtures or docs.

## 8. Known limits and follow-ups
- Hijri check is approximate (tabular calendar). Owner 2026-12-15: `hijridate` (Umm
  al-Qura) in a small PR after the demo, or before it (vetting + audit) if the real file's
  preview shows many licenses skipped for a Hijri-only date.
- Regions are not created by the import or the API.
- A status in the sheet is applied only to a new license.
- A license whose number column is empty is skipped even when its date is filled.
- The new kinds have no renewal workflow; no case opens for them until one is added.

## Web: branches list and branch page (frontend session)

Built in `feat/web-branches` (PR #100) on an interim read-only source, before the API above merged. Next step: move `web/src/lib/branches-source.ts` to `GET /branches/details` and `GET /branches/{id}` (the screens keep their types), then the add / edit / deactivate dialogs and the master sheet import screen of §5.

| | |
|---|---|
| Status | web built on an interim read-only source; the branches API (master-sheet fields, create / edit / deactivate) is on `main` since #99: moving the screens to it and the forms are next |
| Last updated | 2026-12-15, `feat/web-branches` |
| Owners | backend: backend session · web: frontend session |
| Design | owner's P4 spec (2026-12-15) item 1 |

### 1. Purpose and user story
A licensing manager, admin or regional manager finds a branch (search; region, city, status)
and opens it: its master-sheet details and its current licenses, with the way to each license
or its open case.

### 2. Roles

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| licensing manager, admin | `branches:read`, `assets:read` | every branch | search, filter, open a branch, a license or a case |
| regional manager | the same, on a region | the region's branches only (the API scopes `GET /branches` and `GET /assets`) | the same; another region's branch is «الفرع غير موجود» |
| without both permissions | | the shared no-permission page | |

### 3. API endpoints
**Available on `main` (#99, see §3 above):** `GET /branches/details`, `GET /branches/{id}`
(region, state and the master-sheet attributes), `POST /branches`, `PATCH /branches/{id}`. The
screens do not use them yet. The web's type: `BranchProfile` in
`web/src/lib/branch-profile.ts` (align its names with `openapi.json` when the API lands).

**Interim source** (`web/src/lib/branches-source.ts`, replaced when the API merges):
`GET /branches` (code, name, city, municipality), `GET /assets` (the licenses: counts, the
branch's region from its licenses' `region_code`), `GET /regions` and `GET /asset-kinds`
(labels). Every branch is shown as active and the master-sheet fields as «—».

### 4. Data touched
Read only.

### 5. UI screens and states
`/branches` (`web/src/app/branches/`): search (code, name, city, municipality, region), region,
city and status filters (choices from the list), a count, and a table: branch (link), city,
municipality, region, status, licenses, «تحتاج تدخّلًا» (expired, suspended, cancelled or
ending within 30 days). Branches needing attention come first.

`/branches/{code}`: back link; name, code, status; «بيانات الفرع» (municipality, city, region,
opening date, CR, areas, signboard size, showroom status; a note while the master sheet is not
imported); «تراخيص الفرع» (kind, number, expiry, days left, status, «فتح الحالة» when a case
is open and the user may read cases, else «فتح الترخيص»; a note when the branch has more than
200 licenses). A code the API could never hold (empty, over 64 characters, edge spaces, `/ ? # %`
or control characters) is not requested.

| State | What the user sees |
|---|---|
| Loading | the shared loading text |
| Empty | «لا توجد فروع في نطاقك.» |
| No match | «لا توجد فروع مطابقة.» |
| Unknown or out-of-scope code | «الفرع غير موجود» with the way back |
| Error (network / 5xx) | the shared error state with retry |
| 403 | the shared no-permission page |

**Browser check (2026-12-15).** Local stack, invented demo data: list as `admin` (`01`, 22
branches); region and city filters (`02`); status «موقوف» (no match), text search; a branch page
(`03`); an unknown and a malformed code (`04`); `riyadh.manager` (`05`): only «المنطقة الوسطى»
(5 branches), another region's branch is not found. Console clean.

### 6. Tests that prove it

| What | Test |
|---|---|
| Filters, choices, «needs attention», master data missing, code check; the interim source (counts, region from licenses, order, out-of-scope branch is null) | `web/src/lib/branch-profile.test.ts` |

### 7. Security notes
- Read only; scope comes from the API. The page checks `can(branches, read)` and
  `can(assets, read)` and sends nothing without them. The route code is checked against
  `BRANCH_CODE` before any request.

### 8. Known limits and follow-ups
- The screens still read the interim source, although the API with the master-sheet fields and
  the branch state is on `main` (#99); next: read `GET /branches/details` and `/branches/{id}`,
  then the create / edit / deactivate forms against `openapi.json`.
- A branch's region is taken from its licenses: a branch with no license shows «—».
- The list's license counts use the dashboard's interim reads (at most 2000 licenses; the page
  says when the cap was reached).
