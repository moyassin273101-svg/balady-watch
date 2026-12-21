# Review: feat/web-polish-small

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...6fdbb47f379d on 2026-12-21 09:59._

### Verdict
approve

### Findings
None.

### Notes
- Clean refactoring in `CaseDetail` by extracting `buildSteps` and `timelineState` to `lib/case-timeline.ts`, reducing `case-detail.tsx` complexity and keeping file sizes well under the limits.
- The use of `layoutMetadata` with `template: rootTitle().template` correctly handles Next.js metadata inheritance for client route segments like `/assets` and `/admin/robots` without breaking child page title formatting.
- Unit tests cover the new utilities (`page-titles`, `case-timeline`, `stepAccountMismatch`) thoroughly with zero network dependencies.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...dd21ef8cab86 on 2026-12-21 10:22._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/features/case-detail.md:85-86 — rule §10.2 (a handoff file that contradicts the diff): the case-detail handoff still says the timeline shows "the assignee's name and the completion time", but after this diff a done step a person finished shows «أنجزها <name>» in place of the assignee (`web/src/app/cases/[id]/case-detail.tsx:112-117`, `web/src/lib/case-timeline.ts:45`). `docs/features/README.md` says the code wins and the file is fixed in the PR that notices. Fix: update that bullet in the same PR (done steps show the person who completed them; a robot or system close keeps the assignee).
2. **[minor]** docs/features/web-polish.md:46 — rule §10.2: the handoff states the helpers moved out of `case-detail.tsx` "159 → 119 lines"; the diff and the file say 169 → 127 (the pre-image ends at old line 169, the new file has 127 lines). Fix: correct the numbers or drop them.
3. **[minor]** web/src/lib/page-titles.test.ts:56-61 — rule §8.1 (a regression test that guards the fix): the test meant to catch the bug the author hit ("a layout's plain title would stop the root template") only asserts the layout source does not contain the string `pageMetadata(`. A layout with a literal `title: "الأصول"` (the actual regression) passes, and the "names every page" test (lines 44-46) accepts any substring occurrence, including in a comment. Fix: assert the layout's title carries a `template` (e.g. the string `layoutMetadata(` with the route, or import/evaluate the layout's `metadata` and check `title.template`) and check the exact call rather than a free substring.
4. **[nit]** web/src/app/assets/layout.tsx:10, web/src/app/robots/layout.tsx:10, web/src/app/admin/robots/layout.tsx:10 — the three new files end without a trailing newline (`\ No newline at end of file`). Fix: add the newline to match the rest of the repo.
5. **[nit]** web/src/i18n/ar.json:378-379 — the two new keys `accountRegistered` and `accountMismatch` are indented 6 spaces while their siblings use 8. Fix: reindent.
6. **[nit]** web/src/app/assets/import/page.tsx:1-2 (also `assets/upload`, `branches/[id]`, `branches/import`, `cases/[id]`, `cases/page.tsx`, `tasks/page.tsx`, `tasks/open`, `audit`, `admin/case-triggers`) and web/src/app/cases/[id]/case-detail.tsx:17 — the new `@/……` import is placed after the `./…` relative import (and `@/lib/case-timeline` after `@/lib/time-text`), against the repo's external → `@/` → `./` and alphabetical order used in the surrounding files. Fix: move the import up beside the other `@/lib` imports.
7. **[nit]** web/src/lib/page-titles.test.ts:8 — the test locates `src/app` with `process.cwd()`, while the other filesystem test (`i18n/arabic-copy.test.ts:12`) resolves from `import.meta.url`; running vitest from anywhere but `web/` makes this test look at the wrong directory. Fix: `fileURLToPath(new URL("../app", import.meta.url))`.

### Notes
- I checked the four PNGs under `docs/features/web-polish/`: invented demo names (`نورة الشمري`, `خالد الغامدي`, `سارة القحطاني`), case ref `BW-CASE-000009`, branch `JBL-003` / «فرع الفنار», no license numbers, emails, tokens or secrets.
- Two portals sharing a step key (the case `stepAccountMismatch` now handles): `robot-definition-form-fields.tsx:179-183` still renders `<option key={s.step_key} value={s.step_key}>` for every step, so such steps appear as duplicate React keys/options with the same value and cannot be told apart when choosing. Pre-existing, not introduced here, but the new warning makes the sharing visible.
- The sticker-relevant sections of the PR (MCP verification, "Security review (Claude, extra layer)") are not in the diff, so I could not check §9.1 or §10.3; please confirm they are present and ticked with evidence before the round.
- File sizes are fine: `case-detail.tsx` (exempt list) shrank 169 → 127; the new files and components are well under the 300/60 limits, and the new behaviour (titles, `completedBy`, `stepAccountMismatch`) has tests (§8.1).
- No API contract, permission, route or dependency changed; the warning is guidance only and the server still decides on save.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...6f23e1542846 on 2026-12-21 11:10._

### Verdict
approve

### Findings
None.

### Notes
- Client component routes (`/assets`, `/robots`, `/admin/robots`) handle metadata cleanly via co-located `layout.tsx` wrappers, preserving the title template for downstream dynamic pages like `/assets/[id]`.
- Extracting `timelineState` and `buildSteps` into `web/src/lib/case-timeline.ts` successfully reduced the oversized `case-detail.tsx` while isolating timeline state logic into dedicated unit tests.
- Arabic strings introduced in `ar.json` adhere to Modern Standard Arabic (فصحى) without colloquial expressions.
