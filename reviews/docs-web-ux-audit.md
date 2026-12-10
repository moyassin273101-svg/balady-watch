# Review: docs/web-ux-audit

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: no answer within 900 s, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...7be25ad930e1 on 2026-12-10 12:48._

### Verdict
`changes requested`

### Findings

1. **[major]** docs/web/UX_AUDIT.md:22-27 — checklist: documentation accuracy / no unverifiable claims. The doc says the `.playwright-mcp/` screenshots "will be added", yet every verdict in §1 (including "bugs today") rests on code reading only. Several of those claims (finding 1 "generic card with retry", finding 5 `can_cancel` ignored, finding 6 card links) are runtime/UI behaviour, and the dashboard card, nav-filter and `*:*` claims are asserted without file:line references. Fix: cite `file:line` for each bug in the "bugs today" list (e.g. `nav.ts visibleNavItems`, `app-shell.tsx`, the robot panel's `can_cancel` use), or mark the unverified ones "to confirm by screenshot" so reviewers can check them.

2. **[major]** docs/web/UX_AUDIT.md:101-103 and §4 — rule: web redirects vs. authorization and the locked security posture. The redirect `/branches?code=XXX → /assets?branch=XXX` and `/audit → /admin?tab=audit` carry a user-controlled query value into a new URL. `next.config.ts redirects()` cannot map a query value into the target unless `has`/`:param` rules are used. The doc does not say how, and it says the `/branches?code=` entry applies "if ever linked". Fix: either drop that row or specify the `has: [{type:'query', key:'code'}]` plus `destination: '/assets?branch=:code'` form. Also state that `branch` and `expires_within` are validated client-side (allowlist/regex) before they reach `GET /assets`.

3. **[major]** docs/web/UX_AUDIT.md:155-160 (PR 1) — checklist: scope. PR 1 bundles the guard, the wildcard fix, the nav rewrite, the logo change and seven redirects. The doc itself says each PR must be "shippable and testable on its own". The wildcard-aware permission check (finding 2) is a security-adjacent change to how permissions are evaluated, and per AGENTS.md such PRs owe a Codex round after 2026-12-22. Fix: split PR 1 into (a) the permission helper and the 403 screen, and (b) the nav rewrite and redirects, and note the Codex-round obligation for (a).

4. **[minor]** docs/web/UX_AUDIT.md:1-6 and §7 R6 — scope: `web/` is owned by OpenCode (CLAUDE.md "do not edit"), but this doc proposes a web redesign and backend requests (R2–R4) that touch the auth and permission policy (`app/authz.py`). The file lives under `docs/web/`, which is fine, but the doc does not say who executes the phases or that R2/R4 are policy changes needing owner approval and an audit-visible PR. Fix: add an "Owner / executor" line, and mark R2 and R4 as authz changes.

5. **[minor]** docs/web/UX_AUDIT.md:11-20 — the doc lists the demo user emails and roles, and mentions reading demo grants through the Postgres MCP. These are demo accounts, so this is acceptable, but the doc commits to the repo a statement that `KC_DEMO_PASSWORD` is unreadable to the agent and that "typing it from `.env`" may be allowed (open question 6). Fix: reword question 6 so that no secret handling procedure is recorded in the repo. Say "the owner signs in" only.

6. **[nit]** docs/web/UX_AUDIT.md:150 — `Each PR … adds no dependency` and the "k6 is N/A" line: the AGENTS.md MCP workflow lists k6 as mandatory evidence per PR. Fix: say "k6: no new endpoint, smoke only" rather than N/A.

7. **[nit]** The status line mixes the baseline commit (`39f4375`) with the head `7be25ad`; the doc says "2026-12-10" without the branch. Fix: state the branch `docs/web-ux-audit`.

### Notes
- I could not open `AGENTS.md`, `docs/REVIEW_CHECKLIST.md` or `docs/DESIGN.md` in this session, so rule numbers are given by topic, not section.item. The Codex-round and k6 claims in findings 3 and 6 follow CLAUDE.md's description of AGENTS.md and should be confirmed against the actual table.
- No code, API or migration is touched, so the file-size, Arabic-copy and openapi rules do not apply. The doc is Markdown under `docs/`, outside the 300-line limit for code files.
- The Arabic strings in the proposal (e.g. «ليست لديك صلاحية لعرض هذه الصفحة») are in Modern Standard Arabic, as the project requires.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...fbe79083eac3 on 2026-12-10 12:55._

### Verdict
`approve with nits`

### Findings

1. **[minor]** docs/web/UX_AUDIT.md:177 — rule 1.1: the redirect plan adds `/dashboard → /`, but the current home `web/src/app/page.tsx:8` still does `redirect("/dashboard")`. If §4 is implemented as written, `/` → `/dashboard` (app router) → `/` (next.config) → `/dashboard` … is an infinite redirect loop. The doc says `/dashboard` "becomes `/`" (§3) but never says the existing server redirect is removed. Fix: state explicitly that `app/page.tsx`'s `redirect("/dashboard")` is dropped (dashboard body moves to `/`), or keep `/dashboard` canonical and drop the config redirect.

2. **[nit]** docs/web/UX_AUDIT.md:68-69 — rule 1.1: the cite `app/admin/robots/use-robots-manage-page.ts:21` points at the `canManage` boolean, not the «not allowed» screen. The actual `NotAuthorized` render is `web/src/app/admin/robots/page.tsx:12-21,50`. Fix: cite `page.tsx` for the screen (keep `:21` only for the flag).

3. **[nit]** docs/web/UX_AUDIT.md:147 — rule 6.1: the remove list says to remove `assets_total` and `generated_at`, but those are `/dashboard/summary` response fields that the page already never displays, so as written it reads as an API contract removal. That is a backend change (`api/schemas.py`, `openapi.json`) outside this web-owned doc's scope. Fix: say "leave unused in the UI" or move any API removal to §7 as a request.

### Notes
- The round-1 findings are all addressed in `fbe7908` (file:line cites, `has`-match redirect + `/assets` validation, PR 1 split, owner/executor line, open-question 6 reworded, k6 wording, branch line).
- I spot-checked the factual claims against the code and they hold: admin `/me` = `["*:*","robots:manage"]` (`app/authz.py:119`), nav exact-string filter (`nav.ts:43`), ignored `can_cancel` (`robot_views.py:114` vs `robot-run-card.tsx:53`), dashboard card links (`dashboard/page.tsx:27,35,43,51`), dead `lib/kpi.ts`/`lib/robot.ts` exports, `/admin/users|roles|audit-log`, and the unused `ar.json` strings.
- This is docs-only and touches no `web/` code, so per-screen Playwright evidence is not strictly due; still make sure the PR description's "MCP verification" section states the screenshots are pending the owner sign-in (REVIEW_CHECKLIST 9.1). The doc does say so.
- Ownership check (AGENTS.md): `docs/` is Claude's area and `docs/web-ux-audit` is not one of the `feat/web-*` prefixes. Round 1 explicitly accepted the `docs/web/` location; the owner should just confirm the branch/area before merge.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...c9b987a724fe on 2026-12-10 13:05._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/web/UX_AUDIT.md:109,180 — rule 1.1: `?expires_within=90` is not the same set as the dashboard card. `expires_within` includes already-expired assets (`app/services/assets.py:22,57-58`), while the `in_renewal_window` card requires `expiry_date >= today` (`assets.py:101-102`). So the proposed home link (line 109) and `/calendar → /assets?expires_within=90` (line 180) would open a list whose count differs from the card and could show expired items on an "upcoming expiries" view. Fix: specify `?expires_within=90&expired=false` (and add `expired` to the URL params in §2/§3), or add an explicit "renewal window" filter.
2. **[nit]** docs/web/UX_AUDIT.md:88,177 — rule 1.1: these cite `app/dashboard/page.tsx` and `app/page.tsx`, while the rest of the doc uses `web/src/...`; the repo also has a backend `app/`, so a reader can look in the wrong tree. Fix: write `web/src/app/dashboard/page.tsx:27,35,43,51` and `web/src/app/page.tsx:8`.
3. **[nit]** docs/web/UX_AUDIT.md:60,68 — rule 1.1: "The only check on a page is the sign-in gate" is contradicted two paragraphs later by "/admin/robots is the only page with a real «not allowed» screen". Fix: say "the only global check is the sign-in gate; the only page-level guard today is `/admin/robots`".
4. **[nit]** docs/web/UX_AUDIT.md:177,195 — rule 1.1: the loop fix (`remove app/page.tsx`'s redirect and move the dashboard body to `/`) is in §4, but PR 1b (line 195) only says "redirects of §4" and PR 5 (line 199) is the home; if an implementer follows the table literally, PR 1b can add `/dashboard → /` while `/` still redirects to `/dashboard`. Fix: make PR 1b's row repeat that it moves the dashboard body to `/` and drops the old server redirect (or defer the `/dashboard` redirect to PR 5).

### Notes
- Spot-checked claims hold: admin `/me` = `["*:*","robots:manage"]` (`app/authz.py:119-121`), exact-string nav filter (`nav.ts:42-43`), ignored `can_cancel` (`robot_views.py:114` vs `robot-run-card.tsx:53`), dashboard card links (`web/src/app/dashboard/page.tsx:27,35,43,51`), unused `/admin/users|roles|audit-log`, placeholder pages, and the dead `lib/kpi.ts`/`lib/robot.ts` exports.
- Ownership/branch: `docs/` is Claude's area in AGENTS.md and `docs/web-ux-audit` is not one of the documented `feat/web-*` / `fix/web-*` prefixes. Round 1 accepted the `docs/web/` location; the owner should confirm the author/area before merge.
- This is docs-only, so per-screen Playwright is not due; per REVIEW_CHECKLIST 9.1, make sure the PR description's "MCP verification" section says the per-role screenshots are pending the owner and names the Postgres MCP use.
- The round-2 nits are addressed: the `/dashboard` loop is documented (line 177), `/admin/robots` cites `page.tsx:12-21,50`, and line 147 no longer asks to remove API fields.
- Next anchors the `has` value regex (`^…$`), so the branch-code allowlist claim at line 165 holds; add a unit test in PR 1b for the rejected `code`.
