# Deraah brand (web)

| | |
|---|---|
| Status | built: part 1 (theme, top bar, sign-in, dashboard, #125) and part 2 (the other screens) |
| Last updated | 2026-12-20, `feat/web-deraah-brand` (#125), `feat/web-deraah-brand-2` |
| Owners | backend: none (look only) · web: frontend session |
| Design | owner's spec of 2026-12-20 (the Figma file could not be opened: the account's daily limit) |

## 1. Purpose and user story
As anyone who signs in, I see the platform in Deraah's identity: its pink, its logo, its
font, a white top bar instead of the side menu. Look only: no behaviour, permission or API
call changed. Out of scope here: Keycloak's own sign-in page (infra/, backend session).

## 2. Roles
No permission changed. The top bar shows exactly the links `visibleNavItems` showed in the
side menu (`lib/page-permissions.ts`); the API still refuses on its own.

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| every signed-in role | the page permissions of `lib/page-permissions.ts` | the bar's links it may open; «المزيد» only when one of its pages is allowed | nothing new |

## 3. API endpoints
None changed.

## 4. Data touched
None.

## 5. UI screens and states
**Theme** (`web/src/app/globals.css`, the one place for colours): brand `#B21063`,
brand-dark `#8E0C4F` (hover), brand-soft `#F8E7F0`, ink `#111111`, muted `#6B6B6B`, surface
`#FFFFFF`, canvas `#F6F6F7`, line `#E6E6E8`, danger `#D92D20`, warning `#E08A00`, success
(`ok`) `#187A4D` (the sheet's `#1E8E5A`, darkened by the owner for 4.5:1 with white). The old
green `#0f6b5c` was only in this file; no colour is written outside it.
**Font:** Readex Pro through `next/font/google` (arabic, latin), self-hosted at build time.
**Icons:** `public/brand/deraah-mark.svg` is the favicon and the apple-touch-icon; the old
`app/favicon.ico` is removed. Logos: `deraah-logo.svg` (pink, top bar) and
`deraah-logo-white.svg` (white, sign-in panel).

| Screen | What the user sees |
|---|---|
| Top bar (`components/layout/app-header.tsx`) | white, 64px, a line under it; the pink logo (40px) on the right; the links «لوحة التحكم، الحالات، مهامي، الأصول، الفروع، الروبوتات، سجل الأحداث» (owner: «مهامي» after «الحالات»), then «المزيد» with «التقويم، التقارير، إدارة الروبوتات، ربط الروبوتات بحالات الرخص، إدارة النظام». Active link: brand-soft with brand SemiBold text. On the left: a 34px brand circle, the name (13 SemiBold), the roles (12 muted), the sign-out button. Under 1280px the links move into the ☰ menu |
| «المزيد» | opens a list under the button; closes on a choice, Escape or a click outside; marked active when the page is one of its links |
| Page frame (`app-shell.tsx`) | canvas background, 32px padding (16px on small screens) |
| Sign-in (`components/layout/sign-in-screen.tsx`) | a 960×560 card: the brand panel (420px) with the white logo, «منصة متابعة التراخيص» (22 SemiBold) and a line of text; the other side «تسجيل الدخول», the Keycloak line, the error when there is one, and «دخول» as wide as the column. The user name and password stay on Keycloak's page |
| Dashboard (`app/dashboard/license-dashboard.tsx`, `components/dashboard/*`) | eight cards, four to a row, the most urgent first: «منتهية، تنتهي خلال 30 يومًا، 31–60، 61–90», then «قيد التجديد، موقوفة، ملغاة، سارية»; each with a 36×4 line in its colour, the count (32 Bold, in its colour) and the name (14 muted). Under them «تحتاج تدخّل» wide on the right and a 440px column on the left: by region, by kind, renewal cases. «قيد التجديد» stays pink (owner) |
| Buttons (`components/ui/form-bits.tsx`) | primary brand with white SemiBold text, radius 10, brand-dark on hover; secondary white with a line border |
| Status badges (`components/ui/status-pill.ts`) | a pill in the status colour, 12 SemiBold: white on danger, ok, brand, neutral; ink on warning and escalated (owner: white fails there). Part 1: the dashboard's action list. Part 2: every status badge (below) |

Loading, empty, error and 403 states are unchanged (`components/ui/screen-state.tsx`).

**Contrast (WCAG AA, normal text 4.5:1):** white on brand 6.67, brand on white 6.18, brand
on brand-soft 5.62, muted on canvas 4.93, white on success 5.34, white on danger 4.83, ink on
warning 7.02, ink on escalated 6.74. The test computes them from `globals.css`.

**Browser check (2026-12-20, local stack, `licensing.manager`):** the sign-in screen, the
dashboard (1440px and 390px with the ☰ menu), «المزيد» (shows «التقويم» only for this role),
and a case page; the tab title «متابعة التراخيص | درعة» (`app.name`, owner); the favicon and apple-touch-icon links point at `deraah-mark.svg`; no
console error or warning; no horizontal scroll at 390px.

| Before | After |
|---|---|
| ![](deraah-brand/01-login-before.png) | ![](deraah-brand/02-login-after.png) |
| ![](deraah-brand/03-dashboard-before.png) | ![](deraah-brand/04-dashboard-after.png) |
| ![](deraah-brand/05-case-before.png) | ![](deraah-brand/06-case-after.png) |
| | ![](deraah-brand/07-mobile-menu-after.png) |

**Part 2 (the other screens).** The layout of each screen is unchanged; the spec's shared
rules are applied:

| Where | What changed |
|---|---|
| Status badges | days left (`components/ui/status-badge.tsx`, the dot dropped: the pill carries the colour), the license status (`lib/asset-status.ts`, `asset-status-badge.tsx`), the branch status, the case type, the agent's decisions, the activity log's outcome, a robot's active state, the master import's branch action and «هجري فقط», the license import's «فرع جديد», the branch list's attention count, the case and task states and «مؤرشف» (neutral) |
| Primary buttons | radius 10, brand-dark on hover: «إضافة روبوت», «تشغيل الروبوت», the robot form, the task form (its approve button darkens to ok-ink), the link back to «مهامي»; the danger button darkens to danger-ink |
| Cards | radius 12: the cases board's cards, the branch details and licenses, the branch list and the activity log tables |

**Browser check (2026-12-20, local stack, `admin`):** each screen below at 1440px, no
horizontal scroll. Console: only `net::ERR_BLOCKED_BY_CLIENT` for `localhost:2323` on the
robot pages, the UiPath Robot JS probe, as before this change.

| Screen | Before | After |
|---|---|---|
| Cases | ![](deraah-brand/08-cases-before.png) | ![](deraah-brand/09-cases-after.png) |
| Case | ![](deraah-brand/10-case-before.png) | ![](deraah-brand/11-case-after.png) |
| My tasks | ![](deraah-brand/12-tasks-before.png) | ![](deraah-brand/13-tasks-after.png) |
| Assets | ![](deraah-brand/14-assets-before.png) | ![](deraah-brand/15-assets-after.png) |
| License | ![](deraah-brand/16-license-before.png) | ![](deraah-brand/17-license-after.png) |
| Branches | ![](deraah-brand/18-branches-before.png) | ![](deraah-brand/19-branches-after.png) |
| Branch | ![](deraah-brand/20-branch-before.png) | ![](deraah-brand/21-branch-after.png) |
| Master import | ![](deraah-brand/22-branch-import-before.png) | ![](deraah-brand/23-branch-import-after.png) |
| Robot diagnostics | ![](deraah-brand/24-robots-before.png) | ![](deraah-brand/25-robots-after.png) |
| Robot management | ![](deraah-brand/26-admin-robots-before.png) | ![](deraah-brand/27-admin-robots-after.png) |
| Activity log | ![](deraah-brand/28-audit-before.png) | ![](deraah-brand/29-audit-after.png) |

## 6. Tests that prove it
| What | Test |
|---|---|
| The bar's links and «المزيد»'s, in order; the active link (a page and the pages under it; «إدارة النظام» exact); every role sees the same pages as before | `web/src/components/layout/nav.test.ts` |
| The cards' order: most urgent first, every band once | `web/src/lib/license-dashboard.test.ts` |
| Brand pairs and every status badge at 4.5:1 or more, from the theme file | `web/src/components/ui/status-pill.test.ts` |
| Every license status (and an unknown one) uses a tested pill tone; «قيد التجديد» brand, «ملغاة» danger, unknown neutral | `web/src/lib/asset-status.test.ts` |

## 7. Security notes
Look only. No new input, route, permission or dependency (`next/font` is part of Next). The
SVG files have no script, link or `foreignObject`; they are served as images. The font is
self-hosted, so no request leaves for a font CDN at run time.

## 8. Known limits and follow-ups
- The «اعتماد» button in the task form keeps white on success: 5.34 now (was 3.3).
- Keycloak's sign-in page keeps its own theme (infra/, backend session).
- Filter chips («مفتوحة من لوحة التحكم», the dashboard's region) stay brand-soft: they are
  buttons that clear a filter, not statuses. Secondary buttons keep radius 8 (the spec sets
  radius 10 for the primary only).
