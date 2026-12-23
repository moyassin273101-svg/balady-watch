# Robot clients (batch robot tokens)

| | |
|---|---|
| Status | built (backend and web: `/admin/robot-clients`) |
| Last updated | 2026-12-20, `feat/backend-robot-clients` (renewal v4 PR 2); web screen 2026-12-21, `feat/web-robot-clients`; failed refresh keeps the rows 2026-12-23, `fix/web-robot-tokens-refresh` |
| Owners | backend: Claude Code backend session · web: Claude Code frontend session |
| Design | `docs/features/renewal-v4-design.md` §c, §g |

## 1. Purpose and user story
The daily Masar batch robot (PR 3) is not a user and has no Keycloak session. An admin issues
it a **robot client**: a token that reaches only `/api/v1/rpa/batch/{action}/...` for the
actions listed on it, in one tenant, for at most a year. The token is shown once (stored in the
Orchestrator credential asset); only its SHA-256 is kept. Admins rotate or revoke it.

## 2. Roles
| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| admin (global grant) | `robots:manage` | the tenant's robot clients (never tokens) | create, rotate, revoke |
| robot client (token) | none in Casbin; its `actions` column | its own check | call `/rpa/batch/{its action}/...` |
| any other role | — | — | 403 on the admin routes |

## 3. API endpoints
| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/robot-clients` | `require_global(robots, manage)` | — | `RobotClientOut[]` | no token |
| `POST /api/v1/admin/robot-clients` | same | `RobotClientCreate` (key, display_name_ar, actions ≥ 1, days ≤ 365) | `RobotClientIssued` 201 | token once, `Cache-Control: no-store` |
| `POST /api/v1/admin/robot-clients/{key}/rotate` | same | `RobotClientRotate` (days) | `RobotClientIssued` | old token stops at once |
| `POST /api/v1/admin/robot-clients/{key}/revoke` | same | — | `RobotClientOut` | for good |
| `GET /api/v1/rpa/batch/{action}/check` | robot client token (`api/batch.py`) | `Authorization: Bearer bwr_...` | `BatchCheckOut` | the work/results routes come in PR 3 |

| Status | When | `detail` |
|---|---|---|
| 401 | batch: no, unknown, revoked or expired token, or a user's Keycloak token; user routes: a `bwr_` token | `رمز الروبوت غير صالح أو منتهٍ أو ملغى` / the usual sign-in message |
| 403 | the client does not hold the action; admin routes without `robots:manage` | `هذا الروبوت غير مسموح له بهذا الإجراء` |
| 404 | unknown action; a client of another tenant | |
| 409 | key taken; rotate/revoke a revoked client | |
| 422 | bad key, empty name, no action, unknown action, days outside 1–365 | |
| 429 | over `RATE_LIMIT_ROBOT_BATCH` (30/min per client) or the anonymous limit per address | |

## 4. Data touched
| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `robot_clients` (migration 0024) | write | `tenant_id` from the admin, or from the token's row | `robot_client.create/rotate/revoke`; `robot_client.refused` (denied) |

## 5. UI states
Route `/admin/robot-clients` «توكنات الروبوتات», in the «المزيد» menu for users who hold
`robots:manage` (wildcards included; `lib/page-permissions.ts`, `components/layout/nav.ts`).
Files: `web/src/app/admin/robot-clients/` (page, client component, hook),
`web/src/components/robot-clients/` (table, form, fields, confirm and token dialogs),
`web/src/lib/robot-clients.ts` (validation, status, token state, API calls). Types and Zod
schemas are the generated ones (`types/index.ts`, `schemas/generated/zod.gen.ts`); the four
routes are in `lib/api-contract.ts`, so both directions are checked against the contract.

- **Table:** المفتاح, الاسم العربي, الأفعال (Arabic labels), الحالة (نشط / ملغي / منتهي: revoked
  first, then past `expires_at`), ينتهي في, آخر استخدام («لم يُستخدم بعد» when null), and
  «تدوير الرمز» / «إلغاء الرمز» on rows that are not revoked. «تحديث» reloads the list.
- **«إضافة توكن روبوت»:** key (snake_case, 2–64, starts with a letter), Arabic name (≤ 200),
  actions as checkboxes from the contract's enum, days (90 by default, 1–365). Every rule
  has an Arabic message under its field; the API's own `detail` (409 key taken, 422) shows
  above the buttons.
- **Rotate:** a confirmation that the current token stops at once, with the new token's days
  (90 by default). **Revoke:** a red confirmation that the token stops at once and that it
  cannot be undone.
- **Token dialog** (after create and rotate): the token in monospace, «نسخ الرمز», and
  «الرمز يظهر مرة واحدة فقط؛ احفظه الآن في أصل الاعتماد في Orchestrator». Escape or
  «حفظته، أغلق النافذة» closes it and forgets the token.

| State | What the user sees |
|---|---|
| Loading | «جارٍ التحميل…» |
| No permission | the app shell's no-permission page (the page also checks `robots:manage` itself) |
| List failed (nothing shown yet) | the error with a retry button |
| Refresh failed (rows shown) | the rows stay as they were; above them a banner «تعذّر تحديث القائمة. الصفوف المعروضة من آخر تحميل ناجح وقد لا تكون محدّثة.» with «إعادة المحاولة»; the banner stays while its retry runs (the button spins and keeps its keyboard focus) and goes when a list arrives; the table is never cleared |
| First load failed, rows saved here | those rows under «تعذّر تحميل القائمة. تُعرض فقط التوكنات التي أُنشئت أو عُدّلت في هذه الصفحة، وقد توجد توكنات أخرى.» |
| Refreshing | the rows stay; no loading state in their place |
| Empty | «لا توجد توكنات روبوتات بعد.» |
| Write failed | the API's Arabic message in the form or the dialog; nothing else changes |

Screenshots (local demo data; the token is an invented placeholder put into the answer by
the browser test, never a real one):

![«المزيد» menu before: no robot tokens entry](robot-clients/01-more-menu-before.png)
![/admin/robot-clients before: page not found](robot-clients/02-page-before.png)
![«المزيد» menu after: «توكنات الروبوتات»](robot-clients/03-more-menu-after.png)
![The add form with its Arabic validation messages](robot-clients/04-form-errors.png)
![The token dialog with a placeholder token](robot-clients/05-token-dialog.png)
![The rotate confirmation with the new token's days](robot-clients/06-rotate-confirm.png)
![The revoke confirmation](robot-clients/07-revoke-confirm.png)
![The list after the revoke: status «ملغي», no actions](robot-clients/08-revoked.png)
![A failed refresh: the banner above the rows, which stay (invented rows)](robot-clients/09-refresh-failed.png)

CLI: `robot-client-create KEY --name --action ... [--days]`,
`robot-client-rotate KEY`, `robot-client-revoke KEY`, `robot-client-list`.

## 6. Tests
`tests/test_robot_clients.py`: token shown once and hashed; bad input; taken key; non-admin
403; valid token; no token; wrong token; revoked; expired; action not held; unknown action;
rotation; user session on a batch route; robot token on user routes; other tenant; token never
logged; rate limit; CLI. Route guard and audit coverage lists in `tests/authz_routes.py` and
`tests/test_audit_api.py`.

Web (`web/src/lib/robot-clients.test.ts`): form validation (missing fields, key rules, name
length, unknown actions dropped, days 0 / 366 / 1.5 / text, the contract's maximum); the
statuses; closing the token dialog forgets the token; the list row and the list answer never
carry a token; create and rotate write nothing to the console or to local/session storage
and put no token in a URL; the screen's sources use no query cache, storage, logging or
navigation API; who sees the page and the menu entry. `nav.test.ts`: the «المزيد» order.
Checked in a browser as `admin` on the local stack (2026-12-21): create, rotate, copy,
Escape, revoke; after closing, the token was in neither the page, storage nor the URL.

`web/src/lib/robot-clients-list.test.ts` (2026-12-23, `fix/web-robot-tokens-refresh`): refresh
fails -> the rows already shown stay and the banner shows; the banner stays during its own
retry; a failed first load with rows saved here says only those rows are known; rows saved on the page since the
last list stay too; the loading and full error states only while nothing was shown; a list
that arrives replaces the rows and drops the changes it has; a row saved while a refresh was
on its way is kept. Checked in a browser on the local stack: two rows, the list read made to
fail, «تحديث» -> banner above the same two rows; «إعادة المحاولة» by keyboard -> banner gone.

## 7. Security notes
- Token = `bwr_` + 32 random bytes (`secrets`); only SHA-256 stored; never in logs, audit rows
  or list responses. The `bwr_` prefix lets `verified_claims` refuse it before Keycloak.
- The tenant comes from the client's row, never from the request.
- Refusals of a known client are audited; unknown tokens are only logged (no token text) and
  counted against the client address.
- Codex round owed after 2026-12-22 (`docs/REVIEW_GATE.md`).
- Web: the token lives only in the page's reducer state, a queue shown one dialog at a time,
  and each is dropped when its dialog closes (a create and a rotate finishing together never
  replace an unsaved token). It is never in React Query or Refine's cache (the screen calls
  `apiFetch` itself), never in storage, the URL, a log or an error message, and never fetched
  again. The issued answer's row is the answer without its `token` field (no strict parse, so
  an action value newer than the build cannot lose an issued token). Contract-mismatch logs
  (`lib/contract-log.ts`) hold field paths only, never values. Rows saved on the page stay
  visible when the list itself failed to load, and a failed refresh never clears the rows
  (`lib/robot-clients-list.ts`); the banner's text is fixed, it shows no API detail.

## 8. Limits
- No un-revoke (create a new client). The web offers rotate on an expired client (the API
  allows it) and hides both actions on a revoked one.
- `last_used_at` is written on every call (one row update per call, ≤ 30/min).
