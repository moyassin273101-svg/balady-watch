# Expiry calendar

| | |
|---|---|
| Status | built (web), on the existing `GET /api/v1/assets` |
| Last updated | 2026-12-22, `feat/web-calendar` |
| Owners | backend: none (no API change) · web: Claude Code frontend session |
| Design | replaces the «قريبًا» placeholder at `/calendar` (`web/src/components/layout/nav.ts`, «المزيد») |

## 1. Purpose and user story
As a licensing manager (or any role that reads licenses), I open a month and see which
licenses expire on which day, coloured by how close they are, so that I can plan renewals
before they lapse. I can narrow it to a region, a branch or a license kind, and a link I
share opens the same month and filters.

Out of scope: editing anything from the calendar; Hijri dates; a week or year view.

## 2. Roles
`/calendar` needs `assets:read` (`web/src/lib/page-permissions.ts`). From `app/authz.py`
POLICY, every role has it: `admin` (`*`), `licensing_manager`, `regional_manager`,
`finance_approver`, `accountant`, `branch_officer`, `procurement`, `viewer`,
`robot_operator`.

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| every role above | `assets:read`; the branch filter also reads `GET /branches` like `/assets` does | the licenses of the branches in the grant's scope (the API narrows them) | open a license page; nothing else |

## 3. API endpoints
No new endpoint and no change. The calendar reads only what `/assets` already reads.

| Method and path | Guard | Request | Response schema | Notes |
|---|---|---|---|---|
| `GET /api/v1/assets` | `assets:read` + branch scope (`api/cases.py`) | `expires_within` (days from today, expired included) or `expired=true`; `region`, `branch_code`, `kind`; `limit` (≤ 200), `offset` | `AssetItem[]`, header `X-Total-Count` | sorted by expiry, soonest first (`app/services/assets.py`) |
| `GET /api/v1/branches` | as on `/assets` | — | `BranchOut[]` | the branch and region options (same call as the `/assets` filter) |

**How a month is read** (`web/src/lib/calendar-api.ts`). The API has an upper bound on the
expiry date but no lower one, and sorts soonest first, so the month is the end of the list:
1. The upper end is the month's last day: `expires_within = days(today → last day)` when the
   month ends today or later, else `expired=true` (a month that ended before today).
2. One call with `limit=1` reads the total from `X-Total-Count`.
3. Pages of 200 are read from the end backwards until a page starts before the month's first
   day. Licenses that expired long before the month are not loaded, past that one page.
4. After 10 pages (2000 licenses) the screen says the month is shown in part
   («يعرض التقويم جزءًا من تراخيص هذا الشهر لكثرتها…»).

"Today" is Riyadh's (`riyadhToday` in `web/src/lib/datetime.ts`), the day `days_left` counts
from; an open page checks it every minute, so it moves on after midnight.

**Months shown.** From 2000-01 to the last month the API can return whole: every day within
`expires_within` ≤ 3650 of today (`lastMonth`), about ten years ahead. The arrows stop at
both ends; a `?month=` outside the range opens today's month. All date arithmetic is in `web/src/lib/datetime.ts` (UTC midnights, no device zone).

**Errors** are the API's: the screen shows the shared error state with the API's Arabic
`detail` and «إعادة المحاولة»; a 403 shows the shared "no permission" page. Out-of-scope
licenses never reach the screen (the API filters them).

## 4. Data touched
Read only, through `GET /assets` (table `assets`, joined to `branches` and `regions`, tenant
and branch scope applied by `app/services/assets.py`). No write, no audit row, no event.

## 5. UI screens and states
Route `/calendar` (`web/src/app/calendar/page.tsx`, `expiry-calendar.tsx`); components in
`web/src/components/calendar/`; logic in `web/src/lib/calendar.ts` and `calendar-api.ts`.

| State | What the user sees |
|---|---|
| Before | «التقويم» with «قريبًا» ![The placeholder before this change](expiry-calendar/01-before.png) |
| Month | a Gregorian month, Saturday first (RTL), with «الشهر السابق» / «الشهر التالي» and «اليوم». Each day shows up to three chips: the license kind, the branch code and the band in words («منتهية» / «خلال 30 يومًا» / «خلال 90 يومًا» / «سارية»), in the status-pill colours (danger / escalated / warning / ok), so the colour is never alone. Today is marked. A chip opens `/assets/[id]`. ![December 2026 with the seed's licenses](expiry-calendar/02-month-after.png) |
| «هذا الشهر» | the month's count, the count by kind (most first), the licenses already «قيد التجديد» (status `in_renewal`, or the older `renewing`) with links, and the colour legend ![January 2027](expiry-calendar/03-next-month.png) |
| Filters | region (from the user's branches, «بدون منطقة» when one has none), branch and kind (the `/assets` selects). The month and the filters are in the address bar: `?month=2027-01&region=&branch=&kind=` (codes only; no token and no personal data). A value the API would refuse is dropped. ![Filtered by kind](expiry-calendar/04-filtered.png) |
| Many on one day | three chips and «+N»; «+N» opens the day's full list ![Six licenses on one day: three chips and +3 (staged)](expiry-calendar/05-more.png) |
| Day list | a dialog «تراخيص تنتهي في <day>» with every license of the day: kind, branch, band and days left, status; each opens its page. Escape or «إغلاق» closes it and the focus returns to the day ![The day's full list (staged)](expiry-calendar/06-day-list.png) |
| Empty | «لا تنتهي أي رخصة في هذا الشهر.» with «انتقل إلى شهر آخر، أو غيّر المنطقة أو الفرع أو النوع.»; the grid stays, to move on ![An empty month](expiry-calendar/07-empty.png) |
| Loading | «جارٍ التحميل…» (shared `LoadingState`) |
| Error (network / 5xx) | the shared error state with the API's Arabic detail and «إعادة المحاولة» ![A 503 (staged)](expiry-calendar/08-error.png) |
| Partial | the warning note above, past 2000 licenses for one month and filter (unit-tested, not staged) |
| 403 | the shared "no permission" page |

**Keyboard and screen readers.** The month is an ARIA grid with one day in the tab order.
The arrows move a day (RTL: ArrowLeft is the next day), ArrowUp / ArrowDown a week, Home /
End the week's Saturday / Friday, all inside the month. Enter (or Space) on a day with
licenses opens the day list; on a chip that took the focus (a mouse click), Enter opens
the license. Each day's Arabic label reads the full date and the count
(«الثلاثاء، 22 ديسمبر 2026: لا تراخيص، اليوم»); each chip's label reads kind, branch, band
and days left. The month's name is announced when it changes.

Screenshots: demo data only. 02–04 and 07 are the local seed (branch codes such as
`JED-021`, no license numbers shown); 05, 06 and 08 were staged in the browser with
Playwright `page.route` (`DEMO-01`…`DEMO-06`, «فرع تجريبي»), because the seed has no day
with more than three licenses.

## 6. Tests that prove it
| What | Test |
|---|---|
| Grid starts on Saturday, full weeks, every day once, month lengths, leap years (2028, 2000, not 2100), month shifts across the year | `web/src/lib/calendar.test.ts` "month grid" |
| Day arithmetic across months and leap days; today in Riyadh whatever the device zone | `calendar.test.ts` "calendar-day helpers" |
| Keyboard moves (RTL arrows, weeks, Home / End, stays in the month) | `calendar.test.ts` "keyboard moves" |
| Grouping by day, other months dropped; up to three chips and +N; band by `days_left`; summary by kind and in renewal | `calendar.test.ts` "grouping and overflow" |
| Month and filters round-trip through the address bar; refused values dropped; region options | `calendar.test.ts` "filters in the address bar" |
| The months the calendar opens (2000-01 to the last whole month the API returns) | `calendar.test.ts` "the months the calendar opens" |
| The `GET /assets` parameters: `expires_within` from today, `expired=true` for a past month, the 3650 cap | `calendar.test.ts` "the month's GET /assets query" |
| Reading from the end, stopping at the month's first day, the page cap and `partial`, an empty month, an API error passed through, the filters on every page | `web/src/lib/calendar-api.test.ts` |
| Every Arabic text the screen uses exists | `calendar-api.test.ts` "the screen's Arabic texts" |
| Browser (Playwright, local stack, admin) | every state above; `?month=` and `?kind=` survive a reload; two `GET /assets` calls per month; Enter opens the day list and the focus comes back |

## 7. Security notes
- Authorization is the API's: `GET /assets` applies the role and the branch scope; the
  calendar shows only what it returns. No new route.
- The address bar holds a month and codes (region, branch, kind), checked against the
  generated `GetAssetsAssetsGetQuery` schema before use; nothing else is read from it.
- Texts from the API (branch names, the error detail) are rendered as React text.

## 8. Known limits and follow-ups
**Needs backend** (the calendar uses what exists instead):
1. **An expiry date range on `GET /assets`** (e.g. `expires_from` / `expires_to`, dates).
   Without a lower bound the calendar reads the list from the end (§3), which costs one extra
   page and, for a month with more than 2000 licenses in one filter, stops and says so.
2. **The sort order as part of the contract.** The calendar relies on "soonest expiry first,
   then id" (`app/services/assets.py`); `openapi.json` only says "soonest expiry first" in the
   route's description. A declared `sort` (or a range filter) would make that explicit.
3. **Past months.** `expired=true` is "before today", so a past month reads back from
   yesterday to the month's first day. A date range (1) removes that cost too.

Other limits: Gregorian only; no week view; suspended and cancelled licenses are shown by
their days left like the others (their status shows in the day list).
