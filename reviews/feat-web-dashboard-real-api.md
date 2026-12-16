# Review: feat/web-dashboard-real-api

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...fc9eece261f3 on 2026-12-16 15:53._

### Verdict
approve with nits

### Findings
1. **[minor]** `web/src/components/dashboard/action-list.tsx:31-33` — rule 1.1: for a task reason with `due_at: null` the cell falls back to `daysLeftText(item.days_left, t)`, i.e. the license's expiry countdown in the «المدة» column. The backend emits such rows: `app/services/action_list.py:78,85` puts every actionable task with `Task.due_at IS NULL` into `waiting_on_person` (`~late` = `due_at IS NULL OR due_at > now`), so the row claims a task time that is really the license's days left, contradicting `docs/features/license-dashboard.md:50` ("task items show the task's due time instead of the days left"). Fix: for `isTaskReason(item.reason)` render `due_at ? dueAt : ` a neutral text (e.g. a new key «بدون موعد محدد» or "—"); never fall through to `daysLeftText`.
2. **[minor]** `web/src/app/dashboard/license-dashboard.tsx:40`, `web/src/components/dashboard/action-list.tsx:99` — rule 1.1 (same class as the parked #100 entry in `docs/REVIEW_BACKLOG.md:18`): the `useLoad` key is only `region ?? ""` (and `page`), with no user identity. `use-auth-state.ts:67` re-runs `readSession()` on `addUserLoaded` (`lib/auth-session.ts:42`), which can swap `user` without unmounting the page, so the counts and the action list of the previous sign-in can stay on screen. Fix: include the user in the key, e.g. `${user?.id ?? ""}:${region ?? ""}` and `${user?.id ?? ""}:${region ?? ""}:${page}` (the old code at least carried `allowed`).
3. **[minor]** `docs/features/README.md:24` (and `docs/features/license-dashboard-api.md:5,67-68`) — rule 10.2: the other dashboard handoff row and the API file still say the web page "runs on an interim source" / "only `dashboard-source.ts` changes", while this diff deletes `dashboard-source.ts` and wires the page to `GET /dashboard/licenses` and `GET /dashboard/actions`. Row 29 was updated but row 24 was not, so the index now contradicts itself. Fix: since `license-dashboard-api.md` and that row belong to the backend session, list the correction under the PR's "Requests to other owners"; if the row is treated as shared, update it here.
4. **[minor]** `docs/REVIEW_BACKLOG.md:6-7` (and `docs/features/README.md:29`) — rule 2.4: this is a `feat/web-*` branch, whose area is `web/` plus `web/`'s sections of `docs/features/` (AGENTS.md ownership table); the new note about `scripts/review_gate.py` in `docs/REVIEW_BACKLOG.md` is backend/tooling docs. Fix: move the note (and the index edits that are not the web feature's own row) to a request for the backend session in the PR instead of editing them here.
5. **[nit]** `web/src/components/dashboard/action-list.tsx:110-115` — rule 1.1: when `page > 1` and the server returns no items (the total shrunk since the last load, e.g. after `reload`), no table is rendered and no message is shown; the user sees a blank panel with «صفحة N من N». Fix: when `items.length === 0`, show `EmptyState` for that page or reset `page` to 1 (or clamp to the last page with items).

### Notes
- `07-api-one-region.png` shows invented demo rows only (fictional branch codes such as `RYD-002-SIG`); no customer data, license numbers or secrets.
- The PR body still owes the checklist §9/§10.3 sections ("MCP verification", "Security review (Claude, extra layer)"); since the page now calls `/dashboard/licenses` twice whenever a region is chosen, include the k6 p95 numbers for the dashboard routes (§9.2) with the Playwright/Chrome DevTools evidence.
- Removing the two #97 lines from `docs/REVIEW_BACKLOG.md` is correct: both are fixed by this diff (counts note in `license-dashboard.md:52-54`, exact `band` filter in the chip and list).
- Keeping `bandOf`, `isBand`, `percentOf` and `byUrgency` in `lib/license-dashboard.ts` is justified: `bandOf` is still used by `lib/branch-profile.ts:49`.
- The «المدة» column header now carries a timestamp for task rows (screenshot); if the owner's design can move, a neutral header (e.g. «الموعد / المدة») would read better, but it is not a finding.
