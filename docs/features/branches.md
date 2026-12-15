# Branches (create, edit, deactivate; Excel import of branches)

| | |
|---|---|
| Status | backend only; the branch screen and the import screen are not built |
| Last updated | 2026-12-15, `feat/backend-branches` |
| Owners | backend: backend session · web: frontend session |
| Design | P4 (branches API); owner 2026-12-15: no delete, scoped, audited, branch-only Excel import; `docs/DECISIONS.md` |

## 1. Purpose and user story
- As a licensing manager, I add, rename and close (deactivate) the branches I am responsible
  for, so that licenses and cases always hang on the right branch.
- As the owner, I import the company's branch list from Excel once (preview, then commit), so
  that the platform starts from the real branches. **The real file is imported through the
  screen, never committed: the repository is public. Tests use fake codes (`TST-...`).**

Out of scope: deleting a branch (never), changing a branch code (never), creating regions.

## 2. Roles

| Role | Permissions used | May do |
|---|---|---|
| admin, licensing manager with a tenant-wide grant | `branches:manage` | everything, every region; also a branch without a region |
| licensing manager, region grant | `branches:manage` | create in their region; edit / deactivate the branches of their region; move a branch only within their regions |
| licensing manager, branch grant | `branches:manage` | edit / deactivate their branch; no create |
| every other role | `branches:read` | read (`GET /branches`, `/branches/details`, `/branches/{id}`) in their scope |

## 3. API endpoints

| Method and path | Guard | Body / params | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/branches` | `branches:read` | — | `BranchOut[]` | unchanged shape; now **active branches only** (before this PR every branch was active) |
| `GET /api/v1/branches/details` | `branches:read` | `include_inactive` (default true) | `BranchDetail[]` | the branch screen: region and state |
| `GET /api/v1/branches/{id}` | `branches:read` | — | `BranchDetail` | 404 outside the scope |
| `POST /api/v1/branches` | `branches:manage` | `BranchCreate` (code, name, city, municipality, region_id) | `BranchDetail` 201 | unknown fields refused |
| `PATCH /api/v1/branches/{id}` | `branches:manage` | `BranchPatch` (name, city, municipality, region_id, is_active) | `BranchDetail` | only the fields sent; the code never changes; no DELETE |
| `GET /api/v1/imports/branches/template` | `branches:manage` | — | .xlsx | the header row |
| `POST /api/v1/imports/branches` | `branches:manage` | multipart `file` | `BranchImportPreview` 201 | nothing written to branches |
| `GET /api/v1/imports/branches/{id}` | `branches:manage` | — | `BranchImportPreview` | the caller's own (admin: any) |
| `POST /api/v1/imports/branches/{id}/commit` | `branches:manage` | — | `BranchImportResult` | all or nothing; idempotent |

**Errors**

| Status | `code` | When |
|---|---|---|
| 403 | — | outside the caller's region (create, move), branch grant creating, no `branches:manage` |
| 404 | — | the branch is missing or outside the scope; another user's import |
| 409 | `branch_code_taken` | the code exists (also an inactive branch: codes are never reused) |
| 409 | `branch_has_running_cases` | deactivating a branch with a running case |
| 409 | `branch_inactive` | uploading or confirming a certificate for a deactivated branch |
| 409 | `import_changed` / 410 `import_expired` | as the license import |
| 422 | — | validation, unknown region (also another tenant's), unknown field, `null` name or `is_active` |

## 4. Data touched
- `branches.is_active` (migration 0021; existing rows true).
- `license_imports.kind` (`licenses` | `branches`): the branch import reuses the table, the
  preview limit per user and the intake cleanup. Each route reads its own kind only.
- `audit_log`: `branch.create`, `branch.update` (before/after), `branch.import_preview`
  (counts), `branch.import` (counts).

**Import rules** (`app/services/branch_import.py`): columns `COLUMNS` (code, name, city,
region; the owner sends the exact header names, one place to change). Same file safety as
the license import (.xlsx only, no macros, no formulas, size and row limits, defusedxml).
A row creates a branch (name required), updates an existing one (only filled cells that
differ; an empty cell keeps the value) or is unchanged. Region: the code or the name of an
existing region; unknown is an invalid row (regions are not created). Refused rows: empty or
duplicate code, unknown region, outside the caller's scope (one message; codes are unique in
the tenant, so a manager can still learn that a code exists, also from POST's 409). An inactive branch is updated but not reactivated.

**A deactivated branch:** hidden from `GET /branches`; no case opens for its licenses (daily
check, status change); no certificate upload or license import row for it. Its licenses,
cases and documents stay.

## 5. UI screens and states (spec for the frontend session)
- «الفروع»: table from `/branches/details` (code, name, city, region, state); add / edit
  dialog; a «إيقاف الفرع» / «إعادة التفعيل» action. Show the 409 `detail` (running cases).
- «استيراد الفروع»: same flow as the license import (template, upload, preview table with
  reasons per row, commit, result counts).
- Hide the actions without `branches:manage` (the API refuses on its own).

## 6. Tests that prove it
`tests/test_branches.py` (scope per grant type, validation, audit, deactivation rules,
import preview/commit/idempotency/changed/expired, kinds not mixed, file checks); the route
matrix, audit route list and error documentation tests.

## 7. Security notes
- Rule 3: every route has `require()`; out of scope is 404; region checks on create and move.
- Rule 1: Pydantic limits, `extra="forbid"`, the same Excel safety as the license import.
- Rule 10: every change audited with before/after.
- Public repository: no real branch data in tests, fixtures or docs.

## 8. Known limits and follow-ups
- Exact Excel header names: waiting for the owner (constants in `branch_import.COLUMNS`).
- Regions are not created by the import or the API.
- Reactivating does not reopen anything; the next daily check opens due cases again.
