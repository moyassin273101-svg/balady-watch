# Review: docs/web-ux-audit

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: no answer within 900 s; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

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
