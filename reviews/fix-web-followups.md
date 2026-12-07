# Review: fix/web-followups

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...87f7bd2c0aa5 on 2026-12-07 02:26._

### Verdict
changes requested

### Findings
1. **[major]** web/src/hooks/use-agent-event-stream.test.ts:3 — rule 8.1: the test file defines its own copy of `eventId` and tests that copy. The real `eventId` in `use-agent-event-stream.ts:16` is never imported or run. The tests pass even if the hook's fallback is broken or removed, so they give no regression protection. Fix: `export` `eventId` from the hook module (or move it to a small util) and import it in the test. Delete the local copy.
2. **[minor]** web/src/hooks/use-agent-event-stream.test.ts:11 — rule 8.1: `vi.restoreAllMocks()` does not undo `vi.stubGlobal`. The `crypto` stubs leak into later tests in the same file, and into other files if vitest isolation is off. Today the first test runs before any stub, so it passes only because of test order. Fix: add `afterEach(() => vi.unstubAllGlobals())`, or enable `unstubGlobals: true` in the vitest config.
3. **[minor]** web/src/hooks/use-agent-event-stream.test.ts:16 — rule 8.1: the happy-path test assumes `crypto.randomUUID` exists in the test environment. Under a Node or jsdom setup without it, the UUID regex fails. Fix: stub `randomUUID` explicitly with a fixed value and assert the exact id.
4. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:47 — the file has no trailing newline. The last test (`eventId(42, 5)`) largely duplicates the earlier fallback test. Fix: add the newline and drop or merge the duplicate.
5. **[nit]** web/src/types/timeline.ts:3 — this commit only rewraps a comment, which is not part of "add tests". Fix: split it into a `docs:` commit (rule 7.5, one logical change per commit). It is already a separate commit, so this is fine as long as the PR keeps them separate.

### Notes
- The fallback ID's `Math.random` suffix is fine for UI keys, not for security. The comment in the hook already makes clear it is for unique IDs only.
- The `reviews/<branch>.md` round must cover this commit before the pre-push gate lets it through.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...bb8c3d3c793f on 2026-12-07 02:27._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/types/timeline.ts:3-6 — rule 7.2/1.1 (comment accuracy): The last commit (`a396106`) says it stops the comment claiming `TimelineState`/`upcoming` are in `openapi.json`. The new text still says "the API sends task states plus `upcoming`" and refers to "the API contract's `TimelineState`". A grep of `openapi.json` finds neither name, so the claim is still unverified, and the diff only reflows the sentences. Fix: say these come from the provisional/planned contract (`./provisional`, DESIGN.md), or drop the API claim until `GET /cases/{id}` is in `openapi.json`.

2. **[minor]** web/src/hooks/use-agent-event-stream.test.ts:31-37 — rule 8.1: "generates unique IDs across multiple calls with fallback" can't fail on a collision. Each call gets a different `tick` (`i + 1`), so the IDs differ even if the suffix is constant. Fix: call `eventId(1, 1)` 20 times with the same arguments.

3. **[minor]** web/src/hooks/use-agent-event-stream.test.ts:23,29,42 — rule 8.1: The fallback regex `[0-9a-z]{8}-[0-9a-z]{8}` can fail intermittently. `Math.random().toString(36).slice(2, 10)` sometimes returns fewer than 8 characters. Fix: loosen it to `[0-9a-z]{1,8}`, or mock `Math.random` and `Date.now` to fixed values and assert the exact string. Mocking also covers rule 8.5, which asks tests to pin the clock.

4. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:44 — no trailing newline at end of file. Fix: add one. Check whether the eslint/prettier pre-commit hook requires it.

5. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:19-39 — The three tests asserting the same fallback shape, with `crypto` undefined at lines 21-25 and 40-43 and `randomUUID` not a function at lines 27-31, overlap heavily. The "works with fallback" test adds only different arguments. Fix: merge them or use `it.each`.

### Notes
- The only runtime change is `export` on `eventId`, which is safe. `vitest.config.ts` uses `environment: "node"`, so `crypto.randomUUID` exists in the first test (Node ≥ 19) and `vi.stubGlobal` / `unstubAllGlobals` restores it correctly.
- Everything changed is under `web/`. Confirm the author is the `web/` owner per AGENTS.md, since CLAUDE.md marks `web/` as OpenCode's area (rule 2.4). I did not open AGENTS.md.
- The commit prefixes and one-change-per-commit split look fine. `reviews/fix-web-followups.md` is still untracked, so commit it before the pre-push gate runs.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...64ab0fe29f19 on 2026-12-07 02:28._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/types/timeline.ts:5-7 — rule 7.2 (comments accurate) / 1.1 (the change does what the commit claims): The reworded comment still says "the API sends task states plus `upcoming` for steps not reached". `web/src/types/provisional.ts:48` says `upcoming` lives only in the UI timeline type, and `openapi.json` has no `upcoming` or `TimelineState`. The commit message "do not claim TimelineState/upcoming in openapi.json" says the opposite. Fix: reword to say the API contract has no timeline state yet. For example: "`active`, `not_started` and `upcoming` are UI-derived; the real states come from the task states in DESIGN.md/provisional."

2. **[minor]** commit 64ab0fe — rule 7.5: The commit message "test: merge fallback cases and fix regex; docs: clarify timeline source…" joins two prefixes and two unrelated changes. One is a test refactor. The other is a comment edit in `timeline.ts`, which also has its own commit a396106. Fix: keep the timeline comment edit in a `docs:` commit and the test changes in `test:` commits. Do this before the review gate counts the commits.

3. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:33-39 — rule 8.1: The uniqueness test only checks 20 calls, so it can't tell a real ID from a weak one. It also hides the time component: all 20 calls land in the same millisecond, so uniqueness depends only on `Math.random`. That is probably fine, but the assertion is probabilistic. Fix: use `vi.spyOn(Math, "random")` with different values, or `vi.useFakeTimers()` to pin `Date.now`. Then assert both components deterministically.

4. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:1-9 — rule 8.1: `vi.restoreAllMocks()` in `beforeEach` does nothing, because no spies are created. The "uses crypto.randomUUID when available" test also relies on Node's global `crypto` (Node ≥ 19, `environment: "node"`). Fix: drop `restoreAllMocks`. Optionally stub `crypto` with a fixed `randomUUID` and assert the exact output.

5. **[nit]** web/src/hooks/use-agent-event-stream.test.ts:39 — no trailing newline at end of file (git shows `\ No newline at end of file`). Fix: add one. The eslint/prettier hook may flag it.

### Notes
- The change stays inside `web/`, as `AGENTS.md` requires. It touches no API, so `openapi.json` doesn't need regenerating.
- Exporting `eventId` from a hook module only to test it is acceptable. A small `lib/` util would keep the hook module's public surface clean, but that is optional.
- The fallback regex `[0-9a-z]{1,8}-[0-9a-z]{1,8}` matches the current `Date.now().toString(36)` output. That is 8 characters until about 2059. `Math.random().toString(36).slice(2,10)` can occasionally be shorter than 8, so the `{1,8}` bounds are correct.
- I read the diff and the repo files but did not run `vitest`, so I haven't confirmed the tests pass.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...769006456f93 on 2026-12-07 11:12._

### Verdict
owner approval

### Reason
3dbeb68: test refactor + comment rewrite, reviewed manually by owner

### Approved commits
- 7690064 Merge remote-tracking branch 'origin/main' into fix/web-followups
- 7f79724 Merge remote-tracking branch 'origin/main' into fix/web-followups
- 3dbeb68 test: use it.each for fallback cases; docs: reword timeline comment per DESIGN.md

### Findings
None.
