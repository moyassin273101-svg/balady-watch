# Activity log («سجل الأحداث»)

| | |
|---|---|
| Status | web built on `GET /admin/audit-log` (cursor); search and filters in the browser until server filters exist |
| Last updated | 2026-12-15, `feat/web-audit-log` |
| Owners | backend: backend session · web: frontend session |
| Design | owner's P4 spec (2026-12-15) item 3; `docs/AUDIT.md` (what is recorded) |

## 1. Purpose and user story
An admin answers "who did what, when, and what changed" from the browser: every sensitive
operation the platform records in `audit_log`, newest first.

## 2. Roles

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| admin | `audit:read` (global) | every entry of the tenant | search, filter, open details, load older |
| anyone else | | no menu item; the shared no-permission page; no request is sent | |

## 3. API endpoints

| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/audit-log` | `require_global("audit", "read")` | `limit` (the web sends 200), `cursor` | `AuditEntryOut[]` | newest first; header `X-Next-Cursor` gives the next (older) page, absent on the last |

`apiFetch` now returns `nextCursor` (from `X-Next-Cursor`, positive integers only).

## 4. Data touched
Read only.

## 5. UI screens and states
Route `/audit` (`web/src/app/audit/`), components `web/src/components/audit/`.
- Table: time (Riyadh), user, action (Arabic label and its code), item (kind and id), result
  badge (نجحت / مرفوضة / فشلت), «التفاصيل». The details row shows the request id and each
  field that changed, before and after, as plain text.
- Filters: free text (user, action, item, id, request id), user, action, result, from / to
  (Riyadh days, inclusive). The user and action choices are those in the loaded entries.
- «تحميل الأقدم» loads the next page by its cursor; «وصلت إلى بداية السجل» at the end. While a
  filter is on, a note says it covers the loaded entries only. Once the oldest loaded entry is
  before «من», the button is hidden (older pages cannot match).

| State | What the user sees |
|---|---|
| Loading | the shared loading text |
| Empty log | «لا توجد أحداث مسجّلة بعد.» |
| No match | «لا توجد أحداث مطابقة في المحمّل.» |
| Error (network / 5xx) | the shared error state with retry; a failed older page shows its message above the button |
| 403 | the shared no-permission page |

**Browser check (2026-12-15).** Local stack, invented demo data: as `admin` (`01`) with a details
row open; cursor paging (page size forced to 40 in the browser: 40 → 80 entries, then the end);
filters by user, result (`02`, denied), text and a future date (`03`, no match); as
`licensing.manager` (`04`): no menu item, the no-permission page, no request to the log.

## 6. Tests that prove it

| What | Test |
|---|---|
| Filters (exact user / action / result, case-insensitive text over five fields, Riyadh day bounds), choices, when older pages cannot match, changed fields | `web/src/lib/audit-log.test.ts` |
| `X-Next-Cursor` read as a number, null when absent or not a positive integer | `web/src/lib/api.test.ts` "apiFetch cursor lists" |

## 7. Security notes
- The API decides (`require_global("audit", "read")`); the page also checks `can(audit, read)`
  and sends nothing without it. Values (including before / after) are rendered as React text.
- The log can hold personal data (emails): it is shown only to `audit:read`.

## 8. Known limits and follow-ups
- Search and filters run over the loaded pages only (200 per page). Request to the backend:
  `actor`, `action`, `outcome`, `from`, `to` and `q` on `GET /admin/audit-log`; the web then
  sends them instead of filtering (only `web/src/hooks/use-audit-log.ts` changes).
- No export (CSV) yet.
