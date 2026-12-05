# Review: fix/web-scaffold-review-nits

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - feat/web-scaffold...315ae94 on 2026-12-06 00:00._

### Verdict
`approve with nits`

### Findings
1. **[minor]** web/src/app/tasks/task-inbox.tsx:218 — rule 8.1: the commit "reset the evidence input so the same file can be re-checked" is a bug fix, but no regression test was added. The other two fixes in this diff each have one. Fix: add a component test (Vitest + Testing Library) that fires `change` twice with the same `File` on the evidence input and checks that `validateEvidence` runs both times and the error state updates. If you don't add one, say why in the PR under "Remaining review findings".
2. **[nit]** web/src/lib/time-text.ts:28-31 — rule 1.1: `durationText` now rounds three times in a row (ms → minutes → hours → days), which can push results up past what the real value supports. For example, 35.5 h rounds to 36 h, then 1.5 days, then shows "يومان". Before this change it showed "يوم واحد", and the real value is about 1.48 days. Fix: keep the new behaviour of choosing the unit after rounding, but compute each displayed value from the raw `abs` ms. For example: `const hours = Math.round(abs / HOUR_MS); if (hours < 24) …; return countText("plural.days", Math.round(abs / DAY_MS), t)`. Add a 35.5 h case to the test.

### Notes
- All three commits carry `Co-Authored-By: Claude`, and they change `web/`, which AGENTS.md assigns to Kimi. The git author is the owner, who may edit everything, so rule 2.4 is met. Still, record in the PR description that the owner directed these `web/` edits, so the ownership exception is visible.
- Removing `tasks.openCount` is safe: nothing else in `web/src` references it, and `en.json` has no copy because the provider falls back to Arabic.
- The new `plural.openTasks` forms (zero/one/two/few/many/other) are correct Arabic number agreement. The `it.each` covers 0/1/2/3/11. Adding 100 (`other`) would cover every plural category.
- With the input reset, cancelling the file dialog still clears a previously picked file on browsers that fire `change` with an empty list. This is unchanged from before and acceptable.

## Round 2

_Reviewer: claude - feat/web-scaffold...dd9d416 on 2026-12-06 00:01._

### Verdict
`approve with nits`

### Findings
1. **[nit]** web/src/lib/evidence.test.ts:35 — rule 8.1: the string `"C:\fakepath\receipt.zip"` is not the Windows path it looks like. In JS, `\f` is a form feed and `\r` is a carriage return. The test only checks that `value` is reset to `""`, so it still passes, but a reader will misread the input. Fix: escape the backslashes (`"C:\\fakepath\\receipt.zip"`) or use `String.raw`, on line 35 and again on line 39.
2. **[nit]** web/src/lib/time-text.ts:35 — rule 1.1: `Math.max(1, …)` in the days branch can never change the result. That branch only runs when `hours >= 24`, which means `abs >= 23.5 h`, so `Math.round(abs / DAY_MS)` is already at least 1. The same reasoning applies to the hours branch, where `minutes >= 60` already guarantees at least 1. Fix: drop the `Math.max` call, or add a short comment saying it is defensive only.

### Notes
- I checked the boundary behaviour of `durationText` by hand and it matches the doc comment and the new tests: 59.5 min → "ساعة واحدة", 23.5 h → "يوم واحد", 35.5 h → "يوم واحد", 36 h → "يومان". Minutes, hours and days are each rounded once from the raw value, so there is no double-rounding drift.
- `plural.openTasks` covers all six Arabic plural forms that `Intl.PluralRules("ar")` returns (zero/one/two/few/many/other). The old `tasks.openCount` key is removed and nothing else in the code uses it.
- Side effect of `takePickedFile`: because the input value is always cleared, cancelling the file dialog after a pick no longer fires `change` in Chromium, so the evidence already attached stays. Before this change it was cleared. This seems like the better behaviour, but say so in the PR description.
- Ownership and branch are fine: every changed file is under `web/` (Kimi), and the branch follows the `fix/web-<topic>` pattern. No API change, so `openapi.json` does not need regenerating.
- All user-facing strings added in this diff are Arabic, and the identifiers, comments and commit messages are English with conventional prefixes.

## Round 3

_Reviewer: claude - feat/web-scaffold...c9e79e0 on 2026-12-06 00:03._

I'm finishing the review: the diff is checked, and I'm writing up the results.

### Verdict
`approve with nits`

### Findings
1. **[nit]** web/src/lib/evidence.ts:21 — rule 7.5: commit `dd9d416` is labelled `test:` but it also adds production code. It adds `takePickedFile()` and rewrites the `onChange` handler in `web/src/app/tasks/task-inbox.tsx:218`, which replaces the inline reset from `315ae94`. So one commit mixes a refactor with new tests. Fix: if the history is rewritten before merge, split it into `refactor: extract takePickedFile()` and `test: cover takePickedFile()`. Otherwise, mention it in the PR description.
2. **[nit]** web/src/lib/time-text.ts:35 — rule 7.5: commit `c9e79e0` is labelled `test:` but it also changes `durationText()` by removing `Math.max(1, …)`. That makes it two changes under one prefix, and the code change is not a test. The removal is safe: once `hours >= 24`, `abs >= 23.5 h`, so `Math.round(abs / DAY_MS) >= 1`. Fix: put the code change in its own `refactor:` commit, or note it in the PR.

### Notes
- I traced `durationText()` at the boundaries and it is correct. When `minutes >= 60`, `abs >= 59.5 min`, so `hours >= 1`. When `hours >= 24`, `days >= 1`. Each unit is rounded once from the raw value, so 35.5 h reads "يوم واحد" and 36 h reads "يومان". The new tests cover both sides of each boundary.
- `plural.openTasks` covers every Arabic plural category, and the tests hit each one: 0 is zero, 1 is one, 2 is two, 3 is few, 11 is many and 100 is other. The old `tasks.openCount` key is gone and nothing else references it (`en.json` is still an empty stub, and the provider falls back to Arabic).
- `takePickedFile()` reads the `File` before clearing `input.value`, so clearing the input does not lose the file. The test uses a plain object instead of a real `HTMLInputElement`. That is fine for the logic, but it does not show that a real browser fires `change` again for the same file.
- Rule 2.4 (ownership): every change is in `web/`, which Kimi owns. The commits are authored by the owner, who may edit anything, but they carry a `Co-Authored-By: Claude` trailer. If Claude wrote them, the PR should say the owner approved the cross-area edit. Otherwise Kimi should confirm before merge.
- Rules 3.x, 4.x, 5.x and 6.x don't apply here: there are no backend, schema, workflow or API-contract changes, and `openapi.json` is unchanged.
