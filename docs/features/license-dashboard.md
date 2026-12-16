# License dashboard (P3)

| | |
|---|---|
| Status | built (backend and web): the page reads the backend's dashboard API (#103) |
| Last updated | 2026-12-16, `feat/web-dashboard-real-api` |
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
| regional manager | `assets:read` on a region | that region only (the API scopes every dashboard route) | the same, inside the region |
| without `assets:read` | | the shared no-permission page (page guard and the page) | |

## 3. API endpoints
The backend's API, documented in [`license-dashboard-api.md`](license-dashboard-api.md). Every
shape is the generated contract (`web/src/types`, `web/src/schemas/generated`); the routes are
in `web/src/lib/api-contract.ts`, the calls in `web/src/lib/dashboard-api.ts`.
- `GET /dashboard/licenses[?region=]`: cards, by region, by kind, scope, «حالات التجديد».
  With a region chosen the page asks twice (with and without it): the answer with a region
  holds that region only, and the region panel must keep every region to pick from.
- `GET /dashboard/actions?region=&limit=10&offset=`: «تحتاج تدخّل», ranked and paged by the server.
- `GET /assets?band=&region=`: the list a card opens; the server applies the same band rule,
  so the list's total is the card's count. «بدون منطقة» is `region=-` on all three.

## 4. Data touched
Read only.

## 5. UI screens and states
Route `/dashboard` (`web/src/app/dashboard/`), components in `web/src/components/dashboard/`.
- **Header:** title, «النطاق: كل الفروع» / the region(s) / the number of branches, and
  «آخر تحديث» (`generated_at`).
- **Seven cards** (green, red, orange, yellow, dark red, orange outline, grey): the count and
  its share of the total. A card opens `/assets?band=<band>[&region=<code or ->]`.
- **By region:** a stacked bar per region in the seven colours, most urgent first; a click
  filters the whole page to that region (`?region=`), «عرض كل المناطق» clears it. Branches
  without a region are grouped as «بدون منطقة», which can be chosen too (`?region=-`).
- **By kind:** the same bars per license kind (labels from the server).
- **«تحتاج تدخّل»:** the server's rank: expired with no renewal case, expiring within 30 days
  with no case, suspended, cancelled, a person's task past due, a person's task not yet due,
  expired with a running case. Pages of 10 from the server. Each item opens its `target` (the
  case, else the license); task items show the task's due time instead of the days left. It
  loads on its own: its error has its own retry and never hides the counts, and the reverse.
- **«حالات التجديد»:** active cases, overdue tasks, escalated cases, over the same branches as
  the counts (so they follow the chosen region). Every running case counts, also suspension
  and cancellation cases, not only renewals.
- **Assets list:** opened from a card or region, it shows «مفتوحة من لوحة التحكم: …» with a
  button that drops the filter.
- Numbers in Latin digits (as the rest of the app).

| State | What the user sees |
|---|---|
| Loading | the shared loading text |
| Empty (no license in scope or in the region) | «لا توجد تراخيص في نطاقك.»; the region panel and «حالات التجديد» stay, to pick another region |
| Error (network / 5xx) | the shared error state with «إعادة المحاولة», for the counts and for «تحتاج تدخّل» separately |
| No action needed | «لا يوجد ما يحتاج تدخّلًا الآن.» |
| 403 | the shared no-permission page |

**Browser check (2026-12-15).** Local stack, demo data (invented), screenshots in
`license-dashboard/`: all branches as admin (`01`; the licensing manager's view showed the
same numbers); one region (`02`); the assets list opened from a card (`03`); error (`04`,
forced) and empty (`05`, forced) states; the Riyadh regional manager sees only «المنطقة الوسطى»
(`06`).

**Browser check on the API (2026-12-16).** Local stack, demo data (invented), as admin: every
card's number equals the total of the list it opens (36, 11, 5, 6, 4, 0; and 2 for 0–30 days
in «المنطقة الوسطى»); choosing «المنطقة الوسطى» keeps all five regions to pick from and the
cases follow it (`07`); «تحتاج تدخّل» pages from the server (21 items, page 2 shows task items
that open their case); `?region=-` gives the empty state and the list chip «بدون منطقة». As
the Riyadh regional manager: only «المنطقة الوسطى», and `?region=western` shows zeros.

## 6. Tests that prove it

| What | Test |
|---|---|
| One band per license (`bandOf`, still used by the branch page); every band has a card and a label; percent; group order; card links with the region (`-` included); the region from the address bar; an item's target; every reason has a label | `web/src/lib/license-dashboard.test.ts` |
| One request without a region, two with one (the region list from the unfiltered answer); the action page's `limit` and `offset` | `web/src/lib/dashboard-api.test.ts` |
| A card's `band` and `region=-` reach `GET /assets`; an unknown band sends nothing | `web/src/providers/hybrid-data-provider.test.ts` |
| The answers match the contract (refused otherwise) | `web/src/lib/api-contract.ts` + `api-contract.test.ts` |

## 7. Security notes
- Read only. Scope comes from the API (every dashboard route and `GET /assets` are scoped to
  the caller's branches; a region outside it answers zeros); the page never widens it.
  `?band=` and `?region=` are accepted only as a known band and as the API's own region
  pattern (the generated schema), so nothing else reaches a request.

## 8. Known limits and follow-ups
- On the list a card opened, the list's own filters (branch, kind, expiry, status) narrow it
  further; then its total can be below the card's. Dropping the dashboard filter returns to
  page 1.
- The assets list shows the region's code in its filter note (it has no region names);
  «بدون منطقة» is shown by name.
- «مهام متأخرة» opens `/tasks` (the user's own tasks); a list of all overdue tasks has no screen.
- «حالات التجديد» come with the counts in one answer: if that request fails, they fail with it
  (with its retry); «تحتاج تدخّل» does not.
- «بدون منطقة» shows in the region panel only when a branch without a region has a license
  (the server's group); the demo data has none, so it was checked by `?region=-`.
