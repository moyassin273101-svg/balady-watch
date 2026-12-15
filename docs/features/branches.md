# Branches (list and branch page)

| | |
|---|---|
| Status | web built on an interim read-only source; branches API with master-sheet fields and the create / edit / deactivate forms wait for `feat/backend-branches` |
| Last updated | 2026-12-15, `feat/web-branches` |
| Owners | backend: backend session · web: frontend session |
| Design | owner's P4 spec (2026-12-15) item 1 |

## 1. Purpose and user story
A licensing manager, admin or regional manager finds a branch (search; region, city, status)
and opens it: its master-sheet details and its current licenses, with the way to each license
or its open case.

## 2. Roles

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| licensing manager, admin | `branches:read`, `assets:read` | every branch | search, filter, open a branch, a license or a case |
| regional manager | the same, on a region | the region's branches only (the API scopes `GET /branches` and `GET /assets`) | the same; another region's branch is «الفرع غير موجود» |
| without both permissions | | the shared no-permission page | |

## 3. API endpoints
**Planned (backend, `feat/backend-branches`):** a branch with region, status (active /
inactive), opening date, CR number, areas, signboard size and showroom status from the master
sheet; create, edit, deactivate. The web's type: `BranchProfile` in
`web/src/lib/branch-profile.ts` (align its names with `openapi.json` when the API lands).

**Interim source** (`web/src/lib/branches-source.ts`, replaced when the API merges):
`GET /branches` (code, name, city, municipality), `GET /assets` (the licenses: counts, the
branch's region from its licenses' `region_code`), `GET /regions` and `GET /asset-kinds`
(labels). Every branch is shown as active and the master-sheet fields as «—».

## 4. Data touched
Read only.

## 5. UI screens and states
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

## 6. Tests that prove it

| What | Test |
|---|---|
| Filters, choices, «needs attention», master data missing, code check; the interim source (counts, region from licenses, order, out-of-scope branch is null) | `web/src/lib/branch-profile.test.ts` |

## 7. Security notes
- Read only; scope comes from the API. The page checks `can(branches, read)` and
  `can(assets, read)` and sends nothing without them. The route code is checked against
  `BRANCH_CODE` before any request.

## 8. Known limits and follow-ups
- Master-sheet fields and branch status are not in the API yet; create / edit / deactivate
  forms follow on the backend's API (built against `openapi.json` once it lands).
- A branch's region is taken from its licenses: a branch with no license shows «—».
- The list's license counts use the dashboard's interim reads (at most 2000 licenses; the page
  says when the cap was reached).
