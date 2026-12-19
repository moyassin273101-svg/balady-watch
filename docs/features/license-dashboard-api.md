# License dashboard API (P3)

| | |
|---|---|
| Status | backend API; the web page (#97) runs on an interim source until this merges |
| Last updated | 2026-12-15, `feat/backend-dashboard` |
| Owners | backend: backend session · web: frontend session (`docs/features/license-dashboard.md`) |
| Design | P3; owner 2026-12-15 (dashboard before MFA, the first thing management sees); the web's requests in #96 and #97 |

## 1. Purpose and user story
As a licensing manager, an admin or a regional manager, I open the dashboard and see, for
my branches, how many licenses are in each state. Each license is counted once. A card
opens a list whose total is the card's number. A ranked list shows what needs a person now.

## 2. Roles

| Role | Permission | Sees |
|---|---|---|
| every role with `assets:read` | `assets:read` | counts and license items over the branches of their grant |
| with `cases:read` too | `cases:read` | the cases summary and the task items (overdue, waiting on a person) |

## 3. API endpoints

| Method and path | Guard | Params | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/dashboard/licenses` | `assets:read` | `region` (code, `-`: no region) | `LicenseDashboard` | `as_of`, `bands`, `scope`, `totals`, `total`, `by_region`, `by_branch`, `by_kind`, `cases` |
| `GET /api/v1/dashboard/actions` | `assets:read` | `region`, `limit` (1–100, 20), `offset` | `ActionPage` | `as_of`, `items`, `total` |
| `GET /api/v1/assets` | `assets:read` | new: `band`; `region=-` | `AssetItem[]` + `X-Total-Count` | `band` uses the same rule: the total equals the card |
| `GET /api/v1/branches` | `branches:read` | — | `BranchOut[]` | new: `region` `{id, code, name}` or null |

`region` outside the caller's scope answers empty counts, not another region's numbers.

## 4. Data touched
Read only. **The band rule** (`app/services/bands.py`, one SQL `CASE`, shared by the counts and
`GET /assets?band=`): first match wins:

| Band | Rule |
|---|---|
| `cancelled` | status cancelled |
| `suspended` | status suspended |
| `expired` | status expired, or expiry before `as_of` |
| `in_renewal` | status `in_renewal` «قيد التجديد» (the system's, `docs/features/renewal-submit-first.md`); an expired one stays `expired` |
| `d0_30` | 0–30 days left (today counts as 0) |
| `d31_60` | 31–60 |
| `d61_90` | 61–90 |
| `valid` | more than 90 |

`as_of` is today in Riyadh; `bands` gives each band's days and dates for that day.
Only current licenses (no archived versions) of active branches count.

**Performance:** the counts are one grouped query (branch × kind × band). The scope and the
cases summary add a constant number of queries. The action list is one `UNION ALL` paged in
SQL, plus one query for the page's details. `tests/test_dashboard_api.py` checks that the
query count does not grow with 30 more branches.

**Action list ranks** (then the soonest expiry or due time):

| Rank | `reason` | What | `target` |
|---|---|---|---|
| 0 | `expiry_not_updated` | renewed, but the new expiry could not be read (`docs/features/renewal-submit-first.md`); not listed again as 1 or 2 | asset |
| 1 | `expired_no_case` | expired, no running case | asset |
| 2 | `expiring_no_case` | 0–30 days, no running case | asset |
| 3 | `suspended` | suspended | the running case, else the asset |
| 4 | `cancelled` | cancelled | the running case, else the asset |
| 5 | `overdue_task` | a person's task past its due time | case |
| 6 | `waiting_on_person` | a person's task not yet due | case |
| 7 | `expired_in_case` | expired, a case is running | case |

## 5. For the web (`web/src/lib/license-dashboard.ts` in #97)
The shape follows #97's types, with these differences (only `dashboard-source.ts` changes):
- `as_of` is the Riyadh **date** (`2026-12-15`); the computation time is `generated_at`.
- Extra: `bands` (order and boundaries), `by_branch` (with `branch_id`, `region_code`),
  per item `rank`, `reason_label`, `branch_id`, `region_code`, `expiry_date`, `task_id`,
  `due_at`, `target`.
- Two more reasons: `overdue_task` and `waiting_on_person` (the owner's action list). For
  them `asset_id` is the case's license.
- `ActionPage` also carries `as_of`.
- A card or bar opens `/assets?band=<band>&region=<code or ->`. The `band` filter replaces
  `bandFilters()`, so the list's total is the card's count. «بدون منطقة» is `region=-`; the
  page can pass the group's `key` as is.
- The band order in `totals` and `bands` is the owner's priority. The cards keep their own
  order (`CARD_ORDER`).

## 6. Tests that prove it
`tests/test_dashboard_api.py`:
- the band boundaries;
- the counts and groups, with archived versions and deactivated branches left out;
- card count = list total for every band, for all branches, one region and «بدون منطقة»;
- the scope (a region manager, a region outside the scope);
- the action list's ranks, paging and targets;
- the query count;
- `GET /branches` returns the region.

## 7. Security notes
- Rule 3: `require("assets","read")`; the caller's branch scope is applied in SQL; case figures and task items use the `cases:read` scope; a region outside the scope gives zeros.
- Rule 1: `region` is limited by a pattern and a length; `band` is an enum; `limit` and `offset` are bounded.
- Read only: nothing to audit.

## 8. Known limits and follow-ups
- `GET /dashboard/summary` (the older KPIs) stays as it is; the page no longer needs it.
- The new asset kinds (24h work permit, cleaning contract) appear in `by_kind` once licenses of those kinds exist.
