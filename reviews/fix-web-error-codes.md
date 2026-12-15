# Review: fix/web-error-codes

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...894a5cbe80a3 on 2026-12-15 10:10._

### Verdict
`approve with nits`

### Findings
1. **[nit]** `web/src/app/assets/upload/use-license-upload.ts:137` — rule 8.1: the behaviour the PR advertises ("a reload of a confirmed draft's address shows its saved result") lives only in the hook line `result ?? savedResultOf(draft)`; `savedResultOf` is unit-tested but the wiring is not, and the same PR silently narrows `failedToOpen` from "any 410" to "410 with `draft_expired`". The project has no hook/component tests, so this is not a blocker, but a change of the 410 path with no test is the one thing here a later refactor could undo unnoticed. Fix: extract the rule into a pure helper (e.g. `showResultInsteadOfDraft(result, draft)` and `draftGone(cause)`) in `lib/license-intake.ts` and test them, as done for `isDraftExpired`/`savedResultOf`.
2. **[nit]** `docs/features/license-intake.md:6` — rule 10.1: the new browser-check bullet is dated 2026-12-15 (branch `fix/web-error-codes`) but sits inside the section titled "Browser check (2026-12-14)" and the "Last updated" row still says 2026-12-14. Fix: either give the new evidence its own dated bullet group/heading or update the "Last updated" row, so a reader can tell which check proved what.
3. **[nit]** `docs/features/license-intake.md:176` — rule 10.2: §5 step 3 still says the dialog opens "when the API answers 409 to a confirm sent **without** `case_action`", while the code now opens it on `case_decision_required` whatever was sent (`isCaseDecisionRequired(cause)` no longer checks the sent action, and the states table on line 210 already says so). The two paragraphs of the same file now describe the trigger differently. Fix: align §5 step 3 with the state table ("when the API answers `case_decision_required`; the choice is resent as `case_action`").
4. **[nit]** `web/src/lib/license-intake.test.ts:45` and `:52` — rule 8.1: the fixtures `{ license: { id: 1 }, superseded_id: null, dependency_warnings: [] }` are not a `ConfirmResult` (`asset`, `document_id`, `superseded_asset_ids`, `dependency_warnings`), hidden by `as never`. The test would still pass if `ConfirmResult`'s fields were renamed. Fix: build the fixture from the real shape (`asset`, `superseded_asset_ids`, `document_id`, `dependency_warnings`) so the test pins the contract.

### Notes
- Backend side of the claims checks out: `api/errors.py` `CodedError`/`refusal` emits `code` only on 409/410 and only for `ERROR_CODES`; `app/services/import_plan.py` sends `import_changed`/`import_expired` and is idempotent (`committed_ok=True`, 200 with the saved counts); `app/services/intake.py` `confirm_draft` returns the saved result with 200 and `get_draft` returns a confirmed draft (`confirmed_at`, `result`, `supersedes: null`) even after the 24 hours. So no web claim in the handoff is contradicted by the code.
- The `code` reaches the screen intact: `zLicenseDraftOut` already carries `confirmed_at`/`result` and `ErrorOut.code` exists in `openapi.json`, so nothing new had to be generated; `errorCode()` validating the shape with a snake_case regex and the 409/429 fallbacks look right.
- `docs/features/license-intake.md` §7 "screens branch on the refusal `code` only" is slightly absolute: `use-license-upload.ts:67` still (necessarily) branches on the 404 status, since `ERROR_CODES` covers only 409/410. Consider "on 409/410 refusals".
- The diff is web + docs only and inside the frontend session's area; no API change, so no `openapi.json` regeneration is owed.
- Per the review gate, this PR still needs its own "MCP verification" section (the Playwright evidence is 18–21 in the feature doc) and Claude's "/security-review (extra layer)" note, both of which the diff cannot show — please confirm they are in the PR text, and that the four new screenshots hold only invented test data (public repository).
