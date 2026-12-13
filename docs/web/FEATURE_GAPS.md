# Web feature gaps: what the licensing team still cannot do

Read-only audit of `web/` against `main` at `063a670` (2026-12-13). No code changed.
Question answered: what is missing before Deraah's licensing team can do its daily work from
the web app alone.

Sources: `web/src` (every page and every API call), `openapi.json` (41 operations under
`/api/v1`), `app/authz.py` (the role matrix), `docs/DESIGN.md` v2 (§4, §5, §6),
`docs/DEMO_SCRIPT.md`, `docs/features/case-detail.md`, `docs/web/UX_AUDIT.md` (backlog R1–R6).
Run-time check: §6.

## How to read the tables

- **Type:** `UI only` = the API already has it · `needs API` = backend work first ·
  `needs decision` = the owner decides before anyone builds.
- **Who:** frontend / backend / owner (first name = who starts).
- **Priority:** `must` = must for the pilot · `should` · `later`.
- **Effort:** S ≤ 1 day · M = 2–4 days · L = a week or more (per side).
- **Planned step:** the owner's roadmap, not re-described here:

| Step | Content |
|---|---|
| P1 | Excel import; certificate upload with review and supersede; Civil Defense; suspended / cancelled statuses |
| P2 | Daily robot feed of suspended / cancelled licenses from Balady |
| P3 | Dashboard of license statuses |
| P4 | Branches; full audit log screen |
| P5 | Real UiPath |
| P6 | In-app query / task agent |
| P7 | Contracts |
| R1–R6 | Backend requests of `docs/web/UX_AUDIT.md` §7 (R4 = evidence upload for procurement, regional manager, finance approver) |
| new | Not covered by P1–P7 or R1–R6 (collected in §5) |

## 1. API operations the web never calls

Of the 41 operations, the web calls 24. Three more are for the robot, not the browser
(`POST /rpa/runs/{id}/steps|files|result`). The 14 unused ones:

| Operation | What it offers | Where it belongs | Step |
|---|---|---|---|
| `GET /admin/users`, `POST /admin/users` | list users (roles, active, last login, linked); pre-register by email | Admin | new |
| `POST /admin/users/{id}/roles`, `DELETE …/roles/{grant_id}` | grant / revoke a role on tenant, region or branch | Admin | new |
| `GET /admin/roles` | roles with their permissions | Admin | new |
| `PUT /admin/portal-accounts/{key}` | set the Nafath owner and the robot operator of a portal account | Robots admin | new |
| `GET /admin/audit-log` (`limit`, `cursor`) | audit entries, newest first | Audit log | P4 |
| `GET /portal-accounts/{key}/queue` | the account's running and waiting robot runs | Robots diagnostics | new |
| `GET /regions` | regions | filters on cases and assets | new |
| `GET /asset-kinds` | asset kinds with Arabic names | filters (the web hard-codes five kinds) | new |
| `POST /licenses/upload` | certificate upload: LLM extraction, creates the license | Assets | P1 |
| `GET /licenses` (`status`) | legacy license list | none (`GET /assets` replaces it) | — |
| `POST /check` | run the daily check now (opens due cases) | Admin or dashboard | new |
| `GET /renewal-jobs` | deprecated MVP queue | none | — |

Query parameters offered but not sent: `GET /cases` `state`, `branch_code`, `region`,
`asset_kind`, `assignee_id`, `overdue`, `offset`; `GET /assets` `region`, `status`;
`GET /me/tasks` `offset`; `GET /cases/{id}/agent-steps` `offset`.
Response fields returned but not shown: `DashboardSummary.cases_by_state`, `expired`,
`assets_total`; `AssetItem.open_case_id`, `region_code`; `CaseDetail.documents[]`;
`RobotRunItem.can_cancel`.

## 2. Screens

### 2.1 Dashboard (`/dashboard`)

Today: four number cards (assets in the 90-day window, active cases, overdue tasks, tasks
waiting for people), each a link. No filter, no table, no chart, no export.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| License status board (valid / expiring / expired / suspended / cancelled, by kind and region) | needs API | backend, frontend | must | M | planned (P3) |
| «ما يحتاج تدخّلًا» list (DEMO_SCRIPT §3.1) and the assets table (DESIGN §6.0): only numbers today | UI only (`GET /cases?state=escalated`, `GET /assets?expires_within=`) | frontend | must | S | new |
| Cards open the wrong list: overdue / waiting are scope-wide but open the personal inbox; the 90-day card opens `/assets` unfiltered | UI only, or needs API for "my" counts | frontend (backend for R1) | should | S | R1 |
| `expired` and `cases_by_state` are returned and not shown | UI only | frontend | should | S | new |
| «مهامي المفتوحة» summary on the home page | UI only | frontend | should | S | new (UX_AUDIT PR 5) |
| Daily ≤ 7-day alert to management (DESIGN §5) | needs API | backend | should | M | new |
| «تشغيل الفحص الآن» for the manager (`POST /check`) | UI only | frontend | later | S | new |

### 2.2 Cases list (`/cases`)

Today: Kanban (six state columns) and a table, switch between them; cards link to the case.
Sorted by days left. **Only the first 10 cases are loaded** (seen in the browser, §6). No search, no filter, no paging, no export; table rows
are not links; no action on a case.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| **Bug:** the board asks for `limit=10` and shows «عرض 10 من 13 حالة» with no way to reach the rest. `pagination: { mode: "off" }` still carries Refine's default page size, so the intended 200 (`hybrid-data-provider.ts` `BOARD_LIMIT`) is never sent | UI only | frontend | must | S | new |
| Filters: state, branch, region, kind, overdue, assignee | UI only | frontend | must | M | new |
| Paging past 200 cases (`offset`) | UI only | frontend | must | S | new |
| Table rows open the case | UI only | frontend | must | S | new |
| Search by case reference, license number, branch name | needs API (`GET /cases` has no `q`) | backend, frontend | must | S | new |
| Column sorting (the API has no sort parameter; only client-side within one page) | needs API | backend, frontend | should | S | new |
| Open a case by hand, cancel or close a case | needs API + needs decision | owner, backend | should | M | new |
| Export the list to Excel | needs API | backend, frontend | should | M | new |
| Closed-case archive with a date range | needs API (`opened/closed` range) | backend, frontend | later | S | new |

### 2.3 Case detail (`/cases/[id]`)

Today (see `docs/features/case-detail.md`): header, step timeline, the user's task («تم
التنفيذ» with note and evidence, approve / reject), live agent panel, robot panel (start,
launch, cancel own run, screenshots).

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Documents of the case: `documents[]` is returned, never shown, and has no download URL | needs API (download link) | backend, frontend | must | M | new |
| Attach evidence for another person's task; procurement, regional manager and finance approver cannot upload | needs decision | owner, backend | must | S | R4 |
| Reassign a task (manual assignment on the case, DESIGN §4 rule 1) | needs API | backend, frontend | must | M | new |
| Cancel button on another user's queued run for the licensing manager (`can_cancel` unused) | UI only | frontend | should | S | new |
| Raw tool keys `workflow`, `approval`, `sla` in the agent panel | needs API | backend | should | S | R6 |
| Comments on a case (DESIGN §6.2) | needs API | backend, frontend | should | M | new |
| Escalate, close or cancel by the manager (DESIGN §4) | needs API + needs decision | owner, backend | should | M | new |
| Older agent steps past the first page (`offset`) | UI only | frontend | later | S | new |
| The account's robot queue beside the run card (`GET /portal-accounts/{key}/queue`) | UI only | frontend | later | S | new |
| Real UiPath runs instead of the mock | needs API / setup | backend, owner | must | L | planned (P5) |

### 2.4 My tasks (`/tasks`, `/tasks/open`)

Today: the user's open tasks, tabs «تحتاج إجراءً» / «أُرسلت للتحقق» / «الكل», the action form on
each card, a link to the case; the email link resolver. Order from the API. **Only the first
10 tasks are loaded** (same cause as the cases board, §6).

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| **Bug:** `GET /me/tasks?limit=10`: a user with more than 10 open tasks cannot reach the others (the licensing manager has exactly 10 on screen in the demo) | UI only | frontend | must | S | new |
| Robot operator has no inbox (403 on `/tasks`): finds the case by hand | needs API | backend, frontend | must | M | R3 |
| Link shown to viewer and robot operator, who get the generic error instead of an Arabic "no permission" page | UI only | frontend | must | S | new (UX_AUDIT PR 1a) |
| Evidence upload for procurement, regional manager, finance approver | needs decision | owner, backend | must | S | R4 |
| Finished tasks (history): the API returns open tasks only | needs API | backend, frontend | should | M | new |
| Team view for the licensing manager: all open tasks, by person, with reassign | needs API | backend, frontend | should | M | new |
| Search and filter (branch, step, SLA stage); client-side is enough below 200 | UI only | frontend | should | S | new |
| Open-task count in the sidebar | UI only | frontend | should | S | new |
| Delegation while on leave (DESIGN §4) | needs API | backend, frontend | later | L | new |
| Bulk approve / bulk "done" | needs decision (each needs its own evidence and audit row) | owner | later | M | new |
| Ask the app in plain language, hand a task to the agent | needs API | backend, frontend | later | L | planned (P6) |

### 2.5 Assets (`/assets`)

Today: paged table (20 per page) with search, branch, kind and expiry filters (expired, 7, 30,
90 days). Read-only: no row link, no detail, no create or edit, no sort, no export.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Excel import from the screen (today `python cli.py import` only) | needs API | backend, frontend | must | M | planned (P1) |
| Certificate upload with review before saving, and supersede of the old certificate | needs API (today's `POST /licenses/upload` saves at once) | backend, frontend | must | L | planned (P1) |
| Suspended / cancelled statuses; Civil Defense as a renewed kind | needs API | backend, frontend | must | L | planned (P1) |
| Daily robot feed of suspended / cancelled licenses | needs API | backend | should | L | planned (P2) |
| Add or edit one asset by hand (number, dates, branch), retire one | needs API | backend, frontend | must | M | new |
| Asset detail: its certificate file, its case history, link to the open case (`open_case_id` unused) | UI only for the link; needs API for the rest | frontend, backend | must | M | new |
| Region and status filters | UI only | frontend | should | S | new |
| Kinds from `GET /asset-kinds` instead of the hard-coded five | UI only | frontend | should | S | new |
| Filters in the URL (deep links from the dashboard, shareable) | UI only | frontend | should | S | new (UX_AUDIT PR 3) |
| Column sorting | needs API | backend, frontend | should | S | new |
| Export to Excel | needs API | backend, frontend | should | M | new |
| Hijri date beside the Gregorian one | needs decision, then UI only | owner, frontend | should | S | new |
| Contracts (maintenance, cleaning) as assets with their own flow | needs API | backend, frontend | later | L | planned (P7) |

### 2.6 Branches (`/branches`)

Today: placeholder «قريبًا». The API has only `GET /branches` (code, name, city,
municipality), used as the assets filter.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Branch list and branch profile (its licenses, open cases, people) | needs API for the profile | backend, frontend | must | M | planned (P4) |
| Create, edit, deactivate a branch; move it to another region | needs API | backend, frontend | must | M | planned (P4): confirm the write side is in it |
| Who is responsible for the branch (officer and backup) | needs API | backend, frontend | should | L | new (Assignment Matrix, DESIGN §4) |

### 2.7 Calendar (`/calendar`)

Today: placeholder.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Upcoming expiries by month (list first; a month grid is a choice) | UI only (`GET /assets?expires_within=`); needs decision on list or grid | frontend, owner | should | S–M | new |
| Hijri months in the view | needs decision | owner | later | S | new |
| Until then: remove the link or redirect to `/assets?expires_within=90` | UI only | frontend | must | S | new (UX_AUDIT PR 1b) |

### 2.8 Reports (`/reports`)

Today: placeholder. No report endpoint exists.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Average renewal time, delay by step and by person, avoided fines (DESIGN §6.6) | needs API | backend, frontend | should | L | R5 |
| Export to Excel / PDF for management | needs API | backend, frontend | should | M | new |
| Until then: remove the link | UI only | frontend | must | S | new (UX_AUDIT PR 1b) |

### 2.9 Robots diagnostics (`/robots`)

Today (admin, licensing manager, robot operator): read-only page: browser and Robot JS check,
settings, portal accounts (operator, Nafath owner, active run, queue length), robots, recent
failures. No action.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| «بانتظار التشغيل»: robot steps waiting for this operator, with the run button | needs API | backend, frontend | must | M | R3 |
| The queue itself, run by run (`GET /portal-accounts/{key}/queue`) | UI only | frontend | should | S | new |
| Run history with filters (robot, status, date); only recent failures today | needs API | backend, frontend | should | M | new |
| Real UiPath process check on the operator's PC against production | setup | backend, owner | must | L | planned (P5) |

### 2.10 Robots admin (`/admin/robots`)

Today (global admin): list, create, edit a robot definition (name, process, active); refresh;
Robot JS process list. No delete (the API has none; deactivate instead).

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Set the Nafath owner and the robot operator of a portal account (`PUT /admin/portal-accounts/{key}`; today CLI only) | UI only | frontend | must | S | new |
| A scoped admin sees the page and every call answers 403 | needs API | backend, frontend | should | S | R2 |
| One robots page (diagnostics + definitions tabs), one Robot JS check | UI only | frontend | later | M | new (UX_AUDIT PR 4) |

### 2.11 Admin: users and roles (`/admin`)

Today: placeholder, shown to every role. The API already has users, roles and grants.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Users list, pre-register a user, grant / revoke a role with its scope (tenant, region, branch) | UI only | frontend | must | M | new |
| Roles and what each may do (`GET /admin/roles`) | UI only | frontend | should | S | new |
| **The «إدارة النظام» placeholder is in the sidebar for every role** (seen as licensing manager, branch officer and accountant, §6). `nav.ts` gives the entry no permission: hide it by permission through `can()` (`lib/permissions.ts`); Arabic "no permission" page for a typed URL | UI only | frontend | must | S | new (UX_AUDIT PR 1a) |
| Deactivate / reactivate a user, edit the display name (`is_active` is read-only today) | needs API | backend, frontend | must | S | new |
| Assignment Matrix: who gets which step per branch or region, with a backup (DESIGN §4, §6.7) | needs API | backend, frontend | should | L | new (DESIGN phase "advanced permissions") |
| Delegations (leave cover) | needs API | backend, frontend | later | L | new |
| Workflow template editor, email templates (DESIGN §6.7) | needs API + needs decision | owner, backend | later | L | new |
| Notification settings (who gets which email, reminder times); in-app notifications | needs API + needs decision | owner, backend | later | M | new |
| User profile: my roles and scope, my email preferences (name and role only in the sidebar today; password and MFA stay in Keycloak) | UI only for the read part | frontend | later | S | new |

### 2.12 Audit log (`/audit`)

Today: placeholder, shown to every role. `GET /admin/audit-log` exists (global admin, cursor
paging), with no filter.

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| The screen: who, what, when, outcome, before / after, request id; "load more" | UI only | frontend | must | M | planned (P4) |
| Filters: actor, action, entity, date range | needs API | backend, frontend | must | M | planned (P4): confirm filters are in it |
| Export to Excel | needs API | backend, frontend | should | S | new |
| **The «سجل الأحداث» placeholder is in the sidebar for every role** (seen as licensing manager, branch officer and accountant, §6): hide it by permission through `can()`, like «إدارة النظام» | UI only | frontend | must | S | new (UX_AUDIT PR 1a) |

## 3. Across all screens

| Missing item | Type | Who | Priority | Effort | Step |
|---|---|---|---|---|---|
| Arabic "no permission" page and one page → permission map; five placeholder links leave the sidebar | UI only | frontend | must | M | new (UX_AUDIT PR 1a / 1b) |
| Hijri / Gregorian display: every date is Gregorian (`lib/datetime.ts`); a Hijri expiry read by the robot is left for a person | needs decision | owner, frontend | should | S | new |
| Export (Excel / PDF): no list can be exported | needs API | backend, frontend | should | M | new |
| Bulk actions: none anywhere | needs decision | owner | later | M | new |
| Filters and page in the URL (back button, shareable links): nowhere | UI only | frontend | should | S | new |
| Email replies with an attachment linked to the task (DESIGN §5) | needs API | backend | later | L | new |
| Phone layout check of the daily screens (tasks, case detail): not verified | UI only | frontend | should | S | new |

## 4. Pilot minimum

What the team needs on day one of the pilot, in build order:

1. **Data in:** Excel import, certificate upload with review, add / edit an asset by hand,
   suspended / cancelled statuses (P1 + the "by hand" item).
2. **Branches:** list, create, edit, deactivate (P4).
3. **People:** users, roles and grants screen; deactivate a user; portal-account people (new).
4. **Finding work:** cases filters, search, paging and row links; documents on the case;
   task reassign; the robot operator's inbox (R3); the R4 decision.
5. **Trust:** audit log screen with filters (P4); «إدارة النظام» and «سجل الأحداث» hidden by
   permission (`can()`); "no permission" page; no placeholder links.
   Also the 10-row bug on the cases board and my tasks.
6. **Management:** license status dashboard (P3) with the "needs attention" list.
7. **Real robot:** UiPath (P5).

## 5. New items not covered by P1–P7

Backend requests R1–R6 stay as listed in `docs/web/UX_AUDIT.md` §7. New, by priority:

**Must for the pilot**
- Admin users / roles / grants screen (API exists) and user deactivation (needs API).
- Portal-account people screen (API exists).
- Cases: filters, paging, row links (API exists); search (needs API).
- Case documents: show and download (needs API).
- Task reassign by the licensing manager (needs API).
- Add / edit / retire one asset by hand; asset detail with link to its case.
- Cases board and my tasks load only 10 rows (bug, §6).
- «إدارة النظام» and «سجل الأحداث» hidden by permission through `can()`; "no permission" page;
  the other placeholder links out of the sidebar.
- Dashboard "needs attention" list.

**Should**
- Export to Excel on cases, assets, audit log, reports.
- Hijri date display (owner decides the format).
- Column sorting on cases and assets; URL-held filters.
- Task history and the manager's team view.
- Case comments; manager actions on a case (escalate, close, cancel).
- Robot queue view and run history.
- Calendar list of upcoming expiries.
- Assignment Matrix (DESIGN's "advanced permissions" phase; not in the owner's P1–P7).
- Daily ≤ 7-day alert to management.

**Later**
- Delegations, template editor, email templates, notification settings, user profile.
- Bulk actions; email replies with attachments; closed-case archive; `POST /check` button.

## 6. Run-time check (Playwright MCP, 2026-12-13)

Production build of `main` at `063a670`, the local demo database as it was (13 cases, 62
assets; no `demo-seed`, no reset, no worker), API on `127.0.0.1:8000`. Signed in as four demo
users (`@deraah.test`, invented data) and opened every screen; the API calls of each page were
recorded.

| User | Sidebar | What was seen |
|---|---|---|
| `admin` | all 11 links | Dashboard: four cards, one call (`/dashboard/summary`). Cases: `GET /cases?limit=10&offset=0`, «عرض 10 من 13 حالة». Assets: 62, 20 per page, search + three selects. Branches, calendar, reports, admin, audit: «قريبًا», no API call. Robots admin: add, refresh, edit on four robots |
| `licensing.manager` | 10 links (no «إدارة الروبوتات»), **including «إدارة النظام» and «سجل الأحداث»** | Tasks: 10 on screen (`limit=10`), «تم التنفيذ» and the hand-off decision form. Cases table: 0 links in 10 rows. Case detail: timeline, my task, agent panel; no documents section, no reassign. `/admin/robots`: Arabic "not allowed", no call |
| `officer.ryd001` | 9 links, **including «إدارة النظام» and «سجل الأحداث»** | Scope holds: 2 cases, 6 assets, two branches in the filter. Tasks: one task with the evidence picker. `/robots` typed by hand: API 403 shown as a generic error with «إعادة المحاولة» |
| `accountant` | same 9 links | All 62 assets and 13 cases (global grant), 10 loaded. Tasks: the payment task with the evidence picker. `/robots`: same generic error |

Screenshots (`docs/web/feature-gaps/`):
- `01-admin-dashboard.png`: four numbers, nothing else.
- `02-admin-cases.png`: the board with «عرض 10 من 13 حالة», no filters.
- `03-admin-placeholder.png`: «إدارة النظام» as «قريبًا».
- `04-manager-tasks.png`: the manager's inbox and the sidebar with the two admin links.
- `05-officer-assets.png`: assets limited to the officer's two branches.
- `06-accountant-tasks.png`: the accountant's payment task.

Not checked in the browser: the robot operator, procurement and viewer roles (see
`docs/web/UX_AUDIT.md` and `docs/features/case-detail.md`), phone widths, and a live case
moving (no worker was started).
