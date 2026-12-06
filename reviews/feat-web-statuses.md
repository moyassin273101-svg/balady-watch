# Review: feat/web-statuses

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude - main...c0acdd4 on 2026-12-06 09:35._

### Verdict
`approve with nits`

### Findings
1. **[minor]** web/src/app/assets/page.tsx:11 — rule 2.2 and the AGENTS.md "API contract" section: a production page imports `BRANCHES` from `@/mocks/data` to turn branch codes into names. Once the real data provider replaces the mock, every name will still come from fixture data and won't match the tenant's real branches. `GET /branches` is already in `openapi.json`. Fix: load names with `useList({ resource: "branches" })` and map by `code`. If you'd rather have `branch_name` on `LicenseOut`, ask for it under "Requests to other owners".
2. **[minor]** web/src/app/assets/page.tsx:22 and web/src/app/dashboard/page.tsx:28 — rule 6.1 and the AGENTS.md "API contract" section: both pages read `resource: "assets"` typed as `LicenseOut`, but the contract only has `/licenses`. The rename to `assets` is a locked decision, but the backend hasn't shipped it yet. Against a real backend these calls would return 404. Fix: use `resource: "licenses"`, or add a comment in the PR description saying it depends on the backend `assets` endpoint and list that endpoint under "Requests to other owners".
3. **[minor]** web/src/lib/kpi.ts:8 — rule 1.1: `isInRenewalWindow` drops assets with `days_left < 0`. Expired assets are the most urgent ones, and DESIGN.md §1 plus the CLAUDE.md alert rules both cover already-expired assets. With this filter they don't appear on any dashboard card. Fix: count `days_left <= RENEWAL_WINDOW_DAYS`, or add a separate "expired" KPI card, and update the boundary test in `kpi.test.ts:13`.
4. **[minor]** web/src/hooks/use-agent-event-stream.ts:20 — rule 1.1: the mock feed adds a made-up event every 2.5 s and shows the green "مباشر" badge on every case, including `closed` and `cancelled` ones. On a finished case the UI therefore keeps showing new "approved" agent decisions. Fix: don't start the interval, and keep `live` false, when `c.state` is `closed` or `cancelled`. Also put the fake ticker behind the mock data provider, for example an env flag, so it can't run against real data.
5. **[minor]** web/src/types/provisional.ts:59 — rule 1.1: `"upcoming"` was added to `TaskState`, although the comment above it says it is a timeline-only concept, and `CaseStepState` (line 137) already covers it. As a result, `taskStates.upcoming` gets an Arabic label and `evidence.test.ts:20` tests a task state that the backend lifecycle will never send. Fix: remove `upcoming` from `TaskState`, along with its i18n key and test row, and keep it only in `CaseStepState`.
6. **[nit]** web/src/lib/kpi.ts:25 — rule 1.1: the "overdue" KPI counts `submitted` and `checking` tasks (the test at `kpi.test.ts:44` checks this). At that point the assignee has already pressed "تم" and the agent is the one working, while the SLA ladder in DESIGN.md §5 is aimed at the assignee. The card's hint "تجاوزت موعد الـ SLA" could therefore blame the wrong party. Fix: confirm the definition with the owner, or limit the KPI to `assigned`/`rejected`.
7. **[nit]** web/src/app/cases/[id]/case-detail.tsx:112-113 — rule 1.1: the icons for `skipped` (`X`) and `upcoming` (`SkipForward`) look swapped. A skipped step reads as a failure, and the next step shows a "skip" glyph. Fix: use `skipped: SkipForward` and pick a neutral or arrow icon for `upcoming`.
8. **[nit]** web/src/app/cases/[id]/page.tsx:10 — rule 1.1: `Number(id)` turns a non-numeric segment into `NaN`, which is then passed to `useOne`. Fix: check with `Number.isInteger` and call `notFound()` before rendering the client.
9. **[nit]** web/src/i18n/ar.json — rule 7.2: `caseDetail.openedAt`, `caseDetail.assignee`, `caseDetail.noAssignee` and `agent.tool` are added but never used. Fix: remove them, or use them in the case header.
10. **[nit]** web/src/mocks/case-detail.ts — rule 8.1: `buildCaseSteps` has non-trivial branching (closed, cancelled, no current step, inserting an unknown step) with no tests. Fix: add a small vitest table test, because the timeline UI depends on this logic until the real endpoint exists.

### Notes
- Every changed file is under `web/`, which Kimi owns, and the branch prefix is `feat/web-*`, so ownership (rule 2.4) is fine.
- The branch name is `feat/web-statuses`, but it also adds the dashboard, the assets table and the case detail page. Each commit is a single logical change, so this is acceptable. Still, the PR title and description should cover all four pieces, not only the state rename.
- The new case and task states come from an "approved lifecycle" that isn't written down in `docs/DESIGN.md` or `openapi.json` yet. Ask the backend owner to add them to DESIGN.md §9 and to the contract, so this rename has a reference.
- `export const instant = false` in `cases/[id]/page.tsx` is a valid route-segment option in Next 16.5. No change needed.
- `suppressHydrationWarning` on `<html>` only suppresses attribute mismatches on that one element, so it's acceptable.

## Round 2

_Reviewer: claude - main...e2386f9 on 2026-12-06 09:40._

### Verdict
`changes requested`

### Findings
1. **[major]** web/src/lib/kpi.ts:25 — rule 1.1: Tasks in the `escalated` state are left out of three places. `OVERDUE_TASK_STATES` (and `isWaitingOnHuman` at :36) only include `assigned`/`rejected`. The My Tasks `active` filter (web/src/app/tasks/task-inbox.tsx:19) and `actionable` (task-inbox.tsx:120, web/src/lib/evidence.ts:17) have the same gap. Escalated tasks are the most urgent ones in DESIGN.md §2/§5, but the "متأخرة" and "بانتظار إجراء بشري" KPIs never count them, the default inbox view hides them, and they can't be submitted. Fix: decide with the backend whether `escalated` tasks can still be acted on. If they can, add `escalated` to these state lists and add test cases in `kpi.test.ts` and `evidence.test.ts`. If they can't, say why in the `TaskState` doc comment.
2. **[minor]** web/src/hooks/use-agent-event-stream.ts:39 — rule 1.1: The effect depends on the `c` object, so it re-runs every time it gets a new reference, and Refine gives it one on every `useOne` refetch or invalidation. Each re-run resets `tick` to 0, so new events get ids like `${c.id}-live-1` again while the old ones are still in the list (up to 12). That gives duplicate React keys and the feed restarts from the beginning. Fix: depend on `c.id` and `c.state` only, and keep the counter in a `useRef`, or use a unique id such as `crypto.randomUUID()`.
3. **[minor]** web/src/app/cases/[id]/case-detail.tsx:150 — rule 1.1: The agent and robot panels show invented decisions ("LLM · Claude", confidence %, a robot run marked `failed`) with a live "مباشر" badge and real timestamps. Nothing on screen says the data is demo-only, so it could be taken as real agent output. Fix: add a visible "بيانات تجريبية" marker to both panels until `GET /cases/{id}/events/stream` exists, or gate them behind a demo flag.
4. **[minor]** web/src/i18n/ar.json:128 — rule 1.1: `activeCasesHint` says "مفتوحة أو قيد التنفيذ", but `countActiveCases` also counts `waiting_human` and `escalated`. Fix: change the hint to something like "كل الحالات غير المغلقة أو الملغاة".
5. **[nit]** web/src/types/provisional.ts:44 — rule 2.4: The comment says the case and task state lists are the "approved lifecycle (DESIGN.md §2)", but DESIGN.md has no case or task state enumeration (§2 only describes the human-task flow and §9 lists `cases.state` without values). Fix: point to where these states were approved. Under "Requests to other owners", ask the backend to add them to DESIGN.md §9 and the OpenAPI contract.
6. **[nit]** web/src/components/layout/nav.ts:14 — rule 2.4: The comment says the sidebar order follows DESIGN.md §6, but §6 has no Dashboard screen, and the root page now redirects to `/dashboard` instead of My Tasks (§6 item 1). Fix: update the comment, and ask the backend/owner under "Requests to other owners" to add the dashboard to §6.

### Notes
- Every changed file is under `web/`, so ownership is fine (2.4). There are no API or `openapi.json` changes, and the `assets`, `cases` and `tasks` resources were already mocked on `main`.
- `export const instant = false` in `cases/[id]/page.tsx` is a valid route segment option in Next 16.5 (it's in the segment-config schema).
- The `buildCaseSteps` and KPI helpers have good unit coverage. Consider a small test for `useAgentEventStream` once finding 2 is fixed.
- In `buildCaseSteps`, a `cancelled` case with no current step still marks step 1 as `done` with a timestamp (`Math.max(1, currentIdx)`). That's fine for a demo, but it invents history.
- The new case and task state names change mock data only. Make sure the backend P2 contract (stashed) uses the same values before generated types replace `provisional.ts`.
