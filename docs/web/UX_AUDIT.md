# Web UX audit and redesign proposal (Phase 1: audit + proposal, no code)

Status: **proposal, waiting for the owner's approval.** No redesign code is written until it is
approved.
- **Branch:** `docs/web-ux-audit`, audited against `main` at `39f4375` (2026-12-10).
- **Scope:** `web/` only. Any backend change is listed as a request (§7), not implemented.
- **Who executes:** the owner decides who takes the web phases (§5): the web owner (`web/` is
  OpenCode's area in AGENTS.md) or an agent the owner assigns. Backend requests R2–R4 change the
  authorization policy (`app/authz.py`, `/me`). They need the owner's approval, their own backend
  PR (audited, Codex round owed per AGENTS.md), and tests.

How this was built:
- **Pages and calls:** read from the code under `web/src`.
- **Permissions:** taken from the API (`require(...)` / `require_global(...)` in `api/*.py`, the
  role matrix in `app/authz.py`), not from which buttons are hidden.
- **Demo grants:** read through the read-only Postgres MCP.

Role names below are the platform roles (`app/authz.py`). The demo users who hold them:
- `admin@`: admin, global
- `licensing.manager@`: licensing_manager, global
- `riyadh.manager@`: regional_manager, region `central`
- `officer.ryd001@`: branch_officer, branches RYD-001 and RYD-003
- `accountant@`: accountant, global
- `finance@`: finance_approver, global
- `procurement@`: procurement, global
- `robot.operator@`: robot_operator, global
- `viewer@`: viewer, global

> **Screenshots: not taken yet.** Only the sign-in screen was opened in Playwright (RTL,
> `lang="ar"`, console clean); signing in as the demo users is pending the owner. Every claim
> below comes from the code and the API, with `file:line` references. Claims about what the
> screen shows at run time are marked **(to confirm by screenshot)**. The per-page and per-role
> screenshots (`.playwright-mcp/`, git-ignored) will be described here once taken.

## 1. Inventory

Key to the "who" column: **all** = all 9 roles, through `cases:read`, `assets:read` or
`robots:read`; **G-admin** = admin with a *global* grant (`require_global`).

| Page | Purpose (what it really is today) | Who the API lets in | API calls | What users do there | Overlap | Verdict |
|---|---|---|---|---|---|---|
| `/` | Server redirect to `/dashboard`; no content | — | — | — | Alias of `/dashboard`. The logo links to `/tasks`, not `/` | **Keep as the home** («الرئيسية»); `/dashboard` redirects here |
| `/dashboard` | Four KPI cards (renewal window, active cases, overdue tasks, waiting for people) | all (`assets:read`); case/task counts are over the caller's **scope** | `GET /dashboard/summary` | Read the numbers; click a card to navigate | The "overdue" and "waiting" cards count the whole scope but link to `/tasks`, the *personal* inbox. The "90 days" card opens `/assets` **without** the 90-day filter. `cases_by_state` and `expired` are returned but not shown | **Merge into `/` (الرئيسية)** |
| `/cases` | Kanban + table of cases (200 max) | all (`cases:read`, scoped) | `GET /cases` | Open a case (Kanban cards only; table rows are **not** links) | Dashboard "active cases" | **Keep** (الحالات). Add the filters the API already supports; make rows links |
| `/cases/[id]` | Case header, timeline, my task, live agent panel, robot panel | all (`cases:read`). Actions: `tasks:complete`, `approvals:decide`, `documents:create`, `robots:run`; out of scope → 404 | `GET /cases/{id}`, `/agent-steps`, SSE `/events/stream`, `/robot-runs` (polled); `POST /tasks/{id}/complete\|decide`, `/documents`, `/tasks/{id}/robot-run`, `/robot-runs/{id}/launch\|cancel\|heartbeat\|abandon` | Do the task here, follow the agent and the robot | Same action form as `/tasks` | **Keep** (part of الحالات) |
| `/tasks` | «مهامي»: my open tasks with inline actions | admin + the 6 task roles (`tasks:read`). **viewer and robot_operator get 403** | `GET /me/tasks`; `POST /tasks/{id}/complete\|decide`, `/documents` | The main daily work: «تم التنفيذ», approve/reject, upload evidence | Same form as the case page; dashboard KPIs link here | **Keep** (المهام). The "all" tab equals active + submitted (the API returns only open states); rename it or replace it with real filters |
| `/tasks/open` | Email-link resolver: a one-time token → `/cases/{id}#task-{id}` | any signed-in user; the token is bound to the recipient (403/404/410 messages in Arabic) | `POST /task-links/resolve` | Nothing. It forwards or explains | A pass-through to the case page | **Keep the URL, not in the nav.** Emails already sent point here, so it can neither move nor redirect |
| `/assets` | Paged licence table with search, branch, kind and expiry filters | all (`assets:read`, scoped) | `GET /assets`, `GET /branches` | Find a licence and see its days left | Branch filter = `/branches`; expiry windows = `/calendar` | **Keep** (الأصول); it absorbs `/branches` and `/calendar` |
| `/branches` | **Placeholder** («قريبًا») | no page logic | none | nothing | `/assets` branch filter | **Remove** → redirect to `/assets` (`?branch=` when given). A real branch profile (DESIGN §6.4) is a later feature, not a nav entry today |
| `/calendar` | **Placeholder** | — | none | nothing | `/assets?expires_within=…` | **Remove** → "upcoming expiries" list on الرئيسية + `/assets` filter |
| `/reports` | **Placeholder** | — | none | nothing | — (no report endpoint exists) | **Remove** until a report endpoint exists (backend request R5) |
| `/robots` | «تشخيص الروبوتات»: browser/Robot JS check, settings, accounts, robots, recent failures | admin, licensing_manager, robot_operator (`robots:diagnose`) | `GET /robots/diagnostics` (+ local Robot JS check) | Check that this PC can run the robot; see queues and failures | The robots table repeats the `/admin/robots` table; both run the Robot JS check | **Keep** as الروبوتات, tab «التشخيص» |
| `/admin/robots` | Robot definitions: list, create, edit | **G-admin only** (`require_global robots:manage`) | `GET/POST/PATCH /admin/robot-definitions`, `GET /admin/robot-steps` | Register or deactivate a robot | `/robots` robots table | **Merge** into الروبوتات, tab «التعريفات» (G-admin only) |
| `/admin` | **Placeholder**; the link shows for *every* user | — (the backend has `/admin/users`, `/admin/roles`, unused) | none | nothing | — | **Keep as الإدارة, G-admin only**, built on the existing endpoints: users and roles, then the audit log |
| `/audit` | **Placeholder**; shows for everyone | — (`GET /admin/audit-log`, G-admin, unused) | none | nothing | — | **Merge** into الإدارة, tab «سجل الأحداث» |
| `/auth/callback`, `/auth/silent-callback` | OIDC sign-in and silent renew | — | Keycloak only | — | — | **Keep** (infrastructure; outside the nav and the shell) |

### Findings that are bugs today (fixed in the phases of §5, not now)

1. **No Arabic 403 page and no route guard.** The only check on a page is the sign-in gate
   (`web/src/components/layout/app-shell.tsx:23-25`). A user without permission who types a URL
   gets one of these **(to confirm by screenshot)**:
   - the generic «تعذّر عرض هذه الصفحة» card with a *retry* button
     (`components/ui/screen-state.tsx:29-44`), after the API's 403
     (`/tasks` for viewer and robot_operator, `/robots`, `/dashboard` for a user with no role);
   - a placeholder (`/admin`, `/audit`).

   `/admin/robots` is the only page with a real «not allowed» screen
   (`web/src/app/admin/robots/page.tsx:12-21,50`, from the flag in `use-robots-manage-page.ts:21`).
2. **The admin's links are hidden by mistake.** `/me` returns admin's permissions as the literal
   `["*:*", "robots:manage"]` (`app/authz.py:119-121`), and the nav filter compares strings
   exactly (`web/src/components/layout/nav.ts:42-43`). So admin never sees «تشخيص الروبوتات»,
   although the API allows it. The case page's check for `tasks:complete_escalated` has the same
   mismatch (`web/src/lib/human-tasks.ts:35`).
3. **A scoped admin sees the robot registry and then gets an error.** An admin with only a region
   or branch grant still has `robots:manage` in `/me` (permissions ignore scope). They see the
   link and the form, and every call returns 403 (`api/admin_robots.py`, `require_global`). This
   needs a scope-aware flag (request R2).
4. **Links shown to people who cannot use them:**
   - «مهامي» is shown to viewer and robot_operator, who always get a 403 (`nav.ts:29` has no
     permission; `tasks:read` is only for `TASK_ROLES`, `app/authz.py:26,42`);
   - five placeholder links (الفروع، التقويم، التقارير، إدارة النظام، سجل الأحداث) are shown to everyone.
5. **No Cancel button for the licensing manager.** The API sends `can_cancel` per run
   (`app/services/robot_views.py:114`), but no file under `web/src` reads it. The run actions,
   Cancel included, render only when `canRun` (`components/robot/robot-run-card.tsx:53`), which
   is the task's `can_run_robot`. So a licensing_manager may cancel any queued run
   (`robots:cancel_any`) but gets no button **(to confirm by screenshot)**.
6. **Dashboard cards point to the wrong lists** (`app/dashboard/page.tsx:27,35,43,51`):
   - the overdue and waiting counts are scope-wide but open the personal inbox;
   - the 90-day card does not apply the 90-day filter.
7. **Evidence upload refused for three task roles** (`app/authz.py:45,51`). procurement, regional_manager and
   finance_approver can complete tasks but lack `documents:create`. A step that needs evidence
   fails at upload for them (request R4).
8. **The robot operator has no inbox.** robot_operator has no `tasks:read`, so it has no list of
   the robot steps waiting for it. Today it has to find the case by hand (request R3).

## 2. Target information architecture (6 top-level pages)

The starting hypothesis is **accepted with four changes**, each backed by the inventory:
- **(a)** `/tasks/open` stays as a hidden route, because sent emails link to it.
- **(b)** The calendar becomes a list on الرئيسية plus an `/assets` filter, not a calendar
  widget: no endpoint needs one, and the same data is in `GET /assets?expires_within=`.
- **(c)** Reports leave the nav until a report endpoint exists.
- **(d)** The robot registry lives **only** under الروبوتات, as an admin-only tab. It is not
  repeated under الإدارة, so there is one place for it.

| # | Page (nav label) | URL | Content | Shown in the nav when `/me` allows (and enforced by the API) |
|---|---|---|---|---|
| 1 | الرئيسية | `/` | **(i)** «مهامي المفتوحة» summary (count + top 5, link to المهام) for `tasks:read` holders; **(ii)** KPI cards over my scope, each linking to the *matching filtered list*; **(iii)** «الانتهاءات القادمة»: assets expiring in ≤ 30 days, sorted, link to `/assets?expires_within=90` | everyone with a role |
| 2 | المهام | `/tasks` | One inbox, tabs «تحتاج إجراءً» / «أُرسلت للتحقق». Optional filter by case state or SLA stage (client-side; the list is ≤ 200) | `tasks:read` |
| 3 | الحالات | `/cases`, `/cases/[id]` | Board/table (rows become links) + filters already in the API: state, branch, region, kind, overdue. The detail page is unchanged apart from fixes 2 and 5 | `cases:read` |
| 4 | الأصول | `/assets` | Today's table + `?branch=`, `?expires_within=` in the URL (deep links from الرئيسية), grouping by branch as an option | `assets:read` |
| 5 | الروبوتات | `/robots?tab=…` | Tabs «التشغيل والتشخيص» (today's `/robots`) and «التعريفات» (today's `/admin/robots`, G-admin only). The Robot JS check runs once for the page | `robots:diagnose` (tab 2: global admin) |
| 6 | الإدارة | `/admin?tab=…` | Tabs «المستخدمون والأدوار» (`/admin/users`, `/admin/roles`; grant/revoke, audited by the API) and «سجل الأحداث» (`/admin/audit-log`, read-only) | global admin |

Route guard rule (every phase): **one map, page → permission, in one place**
(`lib/page-permissions.ts`). The nav filter and a `<RequirePermission>` wrapper both read it. A
page or tab the user may not see renders the Arabic 403 screen «ليست لديك صلاحية لعرض هذه
الصفحة» with a link to الرئيسية, and it makes **no** API call. Hiding is only convenience: the API
still refuses every protected call, and an API 403 inside an allowed page also shows the 403
screen, not «إعادة المحاولة».

### Navigation per role (main task in ≤ 2 clicks)

| Role (demo user) | Sees in the nav | Main task | Clicks |
|---|---|---|---|
| Global admin (`admin@`) | الرئيسية، المهام، الحالات، الأصول، الروبوتات، الإدارة | Grant a role: الإدارة → «المستخدمون والأدوار» (default tab) → the user's row | 1 to the list, 2 to the user |
| Licensing manager (`licensing.manager@`) | الرئيسية، المهام، الحالات، الأصول، الروبوتات | Handle escalations: الرئيسية → card «مصعَّدة» → filtered الحالات | 2 |
| Region manager (`riyadh.manager@`, region central) | الرئيسية، المهام، الحالات، الأصول | Approve: المهام → «اعتماد» on the card | 2 |
| Branch user (`officer.ryd001@`) | الرئيسية، المهام، الحالات، الأصول (own branches only) | Upload a document and press «تم التنفيذ»: المهام → the card's form | 2 (or 1 from the email link) |
| Accountant (`accountant@`) | الرئيسية، المهام، الحالات، الأصول | Confirm a payment: المهام → «تم التنفيذ» with the receipt | 2 |
| Procurement (`procurement@`) | الرئيسية، المهام، الحالات، الأصول | Its tasks in المهام. **Evidence upload is refused by the API today** (finding 7, R4) | 2 once R4 lands |
| Robot operator (`robot.operator@`) | الرئيسية، الحالات، الأصول، الروبوتات | Run the robot: today الحالات → find the case → «تشغيل الروبوت» (3+ clicks, no list). Target: الروبوتات → «بانتظار التشغيل» list → run (2), **needs R3** | 2 with R3 |
| Viewer (`viewer@`) | الرئيسية، الحالات، الأصول | Read status: الرئيسية | 0–1 |

The logo goes to `/` for everyone. Today it goes to `/tasks`, which 403s for two roles.

## 3. Remove list ("no user task needs it")

| Item | Where | Reason |
|---|---|---|
| Nav links الفروع، التقويم، التقارير، سجل الأحداث، إدارة النظام (as a placeholder) | `nav.ts` | Placeholders; nobody can do anything there |
| Pages `/branches`, `/calendar`, `/reports`, `/audit` (placeholder bodies) | `app/*/page.tsx` | Replaced by redirects (§4); `ComingSoon` goes when its last use goes |
| Separate `/dashboard` route | `app/dashboard` | Duplicate of the home; becomes `/` |
| Second «الروبوتات» table and second Robot JS check | `/admin/robots` vs `/robots` | Same robots listed twice; one page, two tabs |
| Tab «الكل» in المهام | `task-inbox.tsx` | Equals active + submitted (the API returns only open states), so it adds nothing |
| Unused summary fields | dashboard | `assets_total` and `generated_at` stay unused in the UI; no task needs them, and the API contract is not changed. `expired` and `cases_by_state` **are shown** on الرئيسية as filters/links |
| Dead exports | `lib/kpi.ts` `count*` (tests only), `lib/robot.ts` `getCaseRobotRuns`, `getRobotDiagnostics` (pages call `useCustom` on the same URLs) | Two ways to fetch the same thing; keep one |
| Unused strings | `ar.json` `app.mockNotice` (mock data is gone), `app.empty` | Not referenced |
| Refine resource `branches` with `list: "/branches"` | `refine-provider.tsx` | Points at a placeholder; keep only the data use (the branch dropdown) |
| Component → route-hook dependency | `robot-definition-form.tsx` imports `@/app/admin/robots/use-robot-form` | Moves with the tab; hooks go to `hooks/` |

Kept on purpose, although rarely used: `/tasks/open` (email links), `/auth/*` (sign-in), the
case board's Kanban (management demo, DESIGN §6.2).

## 4. Old URLs: redirect map

Implemented in `next.config.ts` `redirects()` with `permanent: false` (307) until the new IA is
stable, so browsers do not cache them. A redirect is not authorization: the target page applies
its own guard.

Query values:
- Only one rule carries a user value: `/branches?code=…`. It uses a `has` match:
  `{ source: "/branches", has: [{ type: "query", key: "code", value: "(?<code>[A-Z]{3}-\\d{3})" }],
  destination: "/assets?branch=:code" }`. The regex allowlists the branch code format, so any
  other value falls through to the plain `/branches → /assets` rule. The rule is listed before
  the plain one.
- All the other targets are fixed strings.
- On `/assets`, `branch` and `expires_within` from the URL are validated again before they reach
  `GET /assets`:
  - `branch` must be a code from `GET /branches`;
  - `expires_within` must be one of 7, 30 or 90;
  - anything else is ignored.

| Old URL | New URL |
|---|---|
| `/dashboard` | `/`: the same PR **removes** `app/page.tsx`'s `redirect("/dashboard")` and moves the dashboard body to `/`, otherwise `/` ↔ `/dashboard` loops |
| `/branches` | `/assets` |
| `/branches?code=RYD-001` (format-checked, see above) | `/assets?branch=RYD-001` |
| `/calendar` | `/assets?expires_within=90` |
| `/reports` | `/` |
| `/admin/robots` | `/robots?tab=definitions` |
| `/audit` | `/admin?tab=audit` |
| `/tasks/open?token=…` | **unchanged** (emails) |
| `/cases`, `/cases/[id]`, `/tasks`, `/assets`, `/robots`, `/admin` | unchanged |

The backend builds email links as `{WEB_BASE_URL}/tasks/open?token=…` (`app/services/mailer.py`),
so no backend change is needed for the redirects.

## 5. Phasing (small PRs, each shippable and testable on its own)

| PR | Content | Tests / evidence |
|---|---|---|
| 1a `feat/web-permission-guard` | `lib/page-permissions.ts`, a wildcard-aware permission check (`*:*`, fixes finding 2; replaced by R2's flags when they land), `<RequirePermission>`, the Arabic 403 screen, an API 403 → 403 screen | Unit: permission matching incl. `*:*` and unknown permissions. Playwright: viewer and robot_operator on `/tasks` → 403 screen with no API call. **Touches permissions, so it owes a Codex round** (AGENTS.md "Codex reviews still owed") |
| 1b `feat/web-nav-redirects` | Nav = the 6 pages (placeholders out), logo → `/`, redirects of §4 | Unit: nav per role, redirect rules (incl. a rejected `code`). Playwright: admin sees الروبوتات; each old URL redirects |
| 2 `feat/web-tasks` | One inbox, tabs «تحتاج إجراءً» / «أُرسلت للتحقق», «الكل» removed | Unit + Playwright as accountant (allowed) and viewer (403) |
| 3 `feat/web-assets-filters` | URL-driven filters (`?branch=`, `?expires_within=`), optional grouping by branch, `/branches` and `/calendar` redirects | Unit: URL ↔ filters; Playwright as officer.ryd001 (two branches only) |
| 4 `feat/web-robots-admin-tabs` | الروبوتات tabs (diagnostics, definitions for G-admin), one Robot JS check; الإدارة tabs: users and roles (existing `/admin/users*`, `/admin/roles`), audit log (read-only). Uses `can_cancel` (finding 5) | Playwright: admin (allowed) vs licensing_manager (definitions tab → 403 screen, no call) and a scoped admin once R2 lands |
| 5 `feat/web-home` | الرئيسية: my open tasks, KPIs linking to filtered lists, upcoming expiries | Playwright per role; k6 smoke, or before → after on `/dashboard/summary` if R1 changes it |

Each PR keeps the CSP and headers unchanged, adds no dependency, uses `lib/datetime.ts` for
every date, and keeps user text in MSA Arabic. It also includes the full MCP evidence of
AGENTS.md. k6: no PR here adds or changes an endpoint, so it is a smoke run only, unless R1
changes `/dashboard/summary` (then before → after on that endpoint).

## 6. Visual direction (low fidelity, RTL)

All three options use the current Tailwind tokens and components: `bg-surface`, `border-line`,
`text-ink`/`text-muted`, the `brand`/`ok`/`warning`/`danger`/`escalated` tones, `StatusBadge`
and `ScreenState`. They add no new UI framework, font or CDN.
- **Contrast:** text on `*-soft` badges uses the `*-ink` tokens, which already pass WCAG AA in
  the current palette. Any new pairing gets checked in PR 1.
- **Keyboard:** the sidebar and tabs are real links/`role="tablist"` with visible focus rings,
  and the 403 screen's link is the first focusable element.

**Option A: keep the right sidebar, six items (recommended).** This is the least change, and
users already know the layout.

```
┌──────────────────────────────────────────────────────────────┬──────────────┐
│ سارة القحطاني · مدير التراخيص                         [خروج] │  بلدي ووتش   │
├──────────────────────────────────────────────────────────────┤──────────────┤
│  الرئيسية                                                    │ ● الرئيسية   │
│  ┌ مهامي المفتوحة (3) ───────────────── [عرض الكل ←] ┐       │   المهام  ③  │
│  │ BW-CASE-000007 · سداد رسوم · فرع الريان · خلال يومين│       │   الحالات    │
│  │ …                                                   │       │   الأصول     │
│  └─────────────────────────────────────────────────────┘       │   الروبوتات  │
│  [ أصول خلال 90 يومًا 12 ] [ حالات نشطة 9 ] [ متأخرة 2 ]       │              │
│  [ بانتظار إجراء 4 ]   ← كل بطاقة تفتح القائمة المفلترة          │              │
│  ┌ الانتهاءات القادمة (≤ 30 يومًا) ─────────────────────┐       │              │
│  │ RYD-001 رخصة بلدي · 5 أيام   │ JED-014 دفاع مدني · 20 يومًا│       │              │
│  └─────────────────────────────────────────────────────┘       │              │
└──────────────────────────────────────────────────────────────┴──────────────┘
```

**Option B: a top bar with tabs, full-width content.** This gives more room to the Kanban and
the case detail. It is weaker on mobile with six items, and it is a bigger change for users.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ بلدي ووتش   الرئيسية | المهام ③ | الحالات | الأصول | الروبوتات | الإدارة   [خروج]│
├──────────────────────────────────────────────────────────────────────────────┤
│                              (page content, full width)                       │
└──────────────────────────────────────────────────────────────────────────────┘
```

**Case detail (same in A and B).** "Your task" comes first, because that is why people open a
case. The live panels sit beside it on wide screens and below it on narrow ones.

```
┌ BW-CASE-000009 · رخصة بلدي · فرع الفناتير · [مغلقة] · متبقٍ 340 يومًا  [← الحالات] ┐
├───────────────────────────────────────────┬─────────────────────────────────┤
│ مهمتك: سداد الرسوم  [ملاحظة] [إرفاق إيصال] │ نشاط الوكيل              ● مباشر │
│        [تم التنفيذ]                        │ 10:42 مسار الحالة · معلومة · 99% │
│ مسار الخطوات                               │ 10:40 فحص الاعتماديات · معتمد    │
│ ✓ التحقق من الاعتماديات   تحقق الوكيل      ├─────────────────────────────────┤
│ ✓ تقديم الطلب             روبوت            │ الروبوت                          │
│ ● سداد الرسوم             مهمة بشرية       │ ✓ فتح البوابة   [صورة]           │
│ ○ تنزيل الرخصة            روبوت            │ ✓ تسجيل الدخول عبر نفاذ           │
└───────────────────────────────────────────┴─────────────────────────────────┘
```

**403 screen (all options).**

```
┌──────────────────────────────────────────────┐
│        ليست لديك صلاحية لعرض هذه الصفحة        │
│  إن كنت تحتاج إليها فاطلبها من مدير النظام.    │
│              [العودة إلى الرئيسية]             │
└──────────────────────────────────────────────┘
```

## 7. Requests to the backend owner (not implemented here)

| # | Request | Why |
|---|---|---|
| R1 | (optional) `/dashboard/summary`: add "my overdue" and "my waiting" counts, or document that the cards are scope-wide | Home cards should match the list they open |
| R2 | `/me`: return effective, **scope-aware** flags (e.g. `is_global_admin`), or expand `*:*` into the concrete permissions | Fixes findings 2 and 3 without the web guessing the policy |
| R3 | A list of robot steps waiting for the signed-in robot operator (e.g. `GET /me/robot-tasks`), or `tasks:read` for robot_operator, limited to robot steps | The operator's main task in 2 clicks (finding 8) |
| R4 | `documents:create` for procurement, regional_manager and finance_approver, or confirm their steps never need evidence | Finding 7 |
| R5 | A reports endpoint (DESIGN §6.6: average renewal time, delay by step and person) before a reports page comes back | Today there is nothing to show |
| R6 | `TOOL_LABELS`: add `workflow`, `approval` and `sla` (also requested in PR #57) | The API should never send raw keys |

## 8. Open questions for the owner

1. **Option A or B** for the navigation? (Recommendation: A.)
2. **Robot registry under الروبوتات (recommended) or under الإدارة?** The hypothesis listed it
   under both. One place avoids two copies.
3. **الإدارة scope for PR 4:** users and roles plus the audit log only? Or also the Assignment
   Matrix, templates and delegations from DESIGN §6.7? Those have no API yet.
4. **Branch profile (DESIGN §6.4):** drop it for now (recommended), or keep `/branches/[code]`
   as a later read-only page linked from الأصول?
5. **Calendar view:** is the «الانتهاءات القادمة» list enough, or does management want a month
   grid later? A grid would need a new UI component, not a new dependency.
6. **Screenshots:** the owner signs in as the demo roles so the Playwright screenshots can be
   taken and described in §1.
