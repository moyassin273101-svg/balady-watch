# Review: fix/web-review-nits

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude - origin/main...830f0c3 on 2026-12-06 15:51._

### Verdict
`approve with nits`

### Findings
1. **[minor]** web/src/hooks/use-agent-event-stream.ts:16 — rule 8.1: the commit fixes a real bug (`crypto.randomUUID` is undefined on plain-HTTP origins, so the live feed would throw), but there is no regression test. Fix: export `eventId` (or test it through the hook) and add a Vitest case that stubs `crypto.randomUUID` as `undefined`. It should check that the fallback returns a non-empty id in the `<caseId>-live-<tick>-` format, and that two calls return different ids.
2. **[nit]** web/src/types/timeline.ts:4 — rule 6.3 / AGENTS.md "API contract": the doc comment talks about "the API contract's `TimelineState`" and says the API "sends task states plus `upcoming`". Neither `TimelineState` nor `upcoming` appears in `openapi.json`, so the comment describes a contract that does not exist yet. Fix: say this is the expected shape of the future `GET /cases/{id}` timeline (not yet in `openapi.json`), or drop the reference until the backend publishes it.
3. **[nit]** 830f0c3 — rule 7.5: one `fix:` commit bundles five separate changes: the timeline type rename and move, the i18n key rename, the corrected KPI hint text, the `randomUUID` fallback, and two comment rewrites. Fix: in future, split unrelated fixes, at least the runtime `randomUUID` fix apart from the type and i18n rename.

### Notes
- Ownership is fine: every changed file is under `web/` on a `fix/web-*` branch (rule 2.4).
- The KPI hints now match the predicates in `web/src/lib/kpi.ts`. `activeCasesHint` covers `open`/`in_progress`/`waiting_human`/`escalated`, and `waitingHumansHint` covers `assigned`/`rejected`/`escalated`.
- The rename is complete. No `CaseStepView`/`CaseStepState` references are left, and `t(\`stepStatus.${step.state}\`)` at `case-detail.tsx:120` resolves for all five `TimelineUiState` values in `ar.json`.
- Renaming `current`→`active` and `pending`→`not_started` also stops the timeline label `pending` from clashing with the `TaskState` value `pending`.
