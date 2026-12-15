# License dashboard (P3)

| | |
|---|---|
| Status | web built on an interim data source; backend API in progress |
| Last updated | 2026-12-15, `feat/web-dashboard` |
| Owners | backend: backend session · web: frontend session |
| Design | owner's P3 design (2026-12-15, no Figma): app style, 7 status cards, by region and kind, action list, renewal cases |

## 1. Purpose and user story
A licensing manager, admin or regional manager opens «لوحة التحكم» and sees, for their scope,
how many licenses are valid, expiring in 0–30 / 31–60 / 61–90 days, expired, suspended or
cancelled, where (region, kind), and which licenses need a person now.

## 2. Roles

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| licensing manager, admin | `assets:read` (all branches) | every region | filter by region, open the filtered list, open a license or case |
| regional manager | `assets:read` on a region | that region only (the API scopes `GET /assets`) | the same, inside the region |
| without `assets:read` | | the shared no-permission page (page guard and the page) | |

## 3. API endpoints
**Planned (backend, in progress):** counts with one status per license and no overlap,
grouped by region, branch and kind; a ranked, paged action list; `as_of` from the server.
The web's types for it are in `web/src/lib/license-dashboard.ts` (`LicenseDashboard`,
`ActionItem`, `ActionPage`, bands `suspended, cancelled, expired, d0_30, d31_60, d61_90, valid`).

**Interim source until it merges** (`web/src/lib/dashboard-source.ts`, the only file that
changes when it does): `GET /dashboard/summary` (`generated_at` → `as_of`; cases),
`GET /assets` (every current license in scope, pages of 200, at most 2000), `GET /asset-kinds`
(labels), `GET /regions` (names; codes when the role lacks `regions:read`). Bands are computed
from the server's `days_left` and `status` (`bandOf`): a manual status first, then the days.

## 4. Data touched
Read only.

## 5. UI screens and states
Route `/dashboard` (`web/src/app/dashboard/`), components in `web/src/components/dashboard/`.
- **Header:** title, «النطاق: كل الفروع» / the region(s) / the number of branches, and
  «آخر تحديث» from the server.
- **Seven cards** (green, red, orange, yellow, dark red, orange outline, grey): the count and
  its share of the total. A card opens `/assets?band=<band>[&region=<code>]`.
- **By region:** a stacked bar per region in the seven colours, most urgent first; a click
  filters the whole page to that region (`?region=`), «عرض كل المناطق» clears it. Branches
  without a region are grouped as «بدون منطقة».
- **By kind:** the same bars per license kind (labels from `GET /asset-kinds`).
- **«تحتاج تدخّل»:** ranked: expired with no renewal case, expiring within 30 days with no
  case, suspended, cancelled, expired with a running case; then by days left. Pages of 10.
  The button opens the case when there is one, else the license.
- **«حالات التجديد»:** active cases, overdue tasks, escalated cases.
- **Assets list:** opened from a card or region, it shows «مفتوحة من لوحة التحكم: …» with a
  button that drops the filter.
- Numbers in Latin digits (as the rest of the app).

| State | What the user sees |
|---|---|
| Loading | the shared loading text |
| Empty (no license in scope) | «لا توجد تراخيص في نطاقك.» |
| Error (network / 5xx) | the shared error state with «إعادة المحاولة» |
| No action needed | «لا يوجد ما يحتاج تدخّلًا الآن.» |
| 403 | the shared no-permission page |

**Browser check (2026-12-15).** Local stack, demo data (invented), screenshots in
`license-dashboard/`: all branches as admin (`01`; the licensing manager's view showed the
same numbers); one region (`02`); the assets list opened from a card (`03`); error (`04`,
forced) and empty (`05`, forced) states; the Riyadh regional manager sees only «المنطقة الوسطى»
(`06`).

## 6. Tests that prove it

| What | Test |
|---|---|
| One band per license (boundaries 0/30/31/60/61/90/91, manual status first); every band has a card, label and list filter; percent; region order; card links; action ranking and pages | `web/src/lib/license-dashboard.test.ts` |

## 7. Security notes
- Read only. Scope comes from the API (`GET /assets` and the summary are scoped to the caller's
  branches); the page never widens it. `?band=` and `?region=` are accepted only as a known
  band and a plain code.

## 8. Known limits and follow-ups
- Interim: the counts are computed in the browser from up to 2000 licenses; past that the page
  says the numbers are partial. A larger tenant needs the planned API (which replaces
  `dashboard-source.ts`).
- A card's list can hold more rows than the card says (`bandFilters`): the list API has no
  lower bound on days left (31–60 also lists 0–30; «سارية» lists every unexpired license),
  cannot leave suspended or cancelled licenses out of a date window, and filters "expired" by
  date only. Request to the backend: a `band` filter on `GET /assets` with the dashboard's rule.
- The dashboard's filter wins over the list's own filter for the same field; dropping it
  returns to page 1.
- Branches without a region are shown as «بدون منطقة» but cannot be chosen (the list cannot
  filter on "no region").
- The assets list shows the region's code in its filter note (it has no region names).
- «مهام متأخرة» opens `/tasks` (the user's own tasks); a list of all overdue tasks has no screen.
