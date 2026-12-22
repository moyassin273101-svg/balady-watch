# Review: feat/web-masar-setup

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...ec7c4244d74f on 2026-12-21 18:05._

### Verdict
approve with nits

### Findings

1. **[minor]** web/src/lib/robot-form.ts:131 — rule 1.2: `errorsFromSave` puts every HTTP 422 under `account_key`, but the backend returns 422 for more than the account: an invalid robot key (`app/services/robot_registry.py:112`), a step with no default action («يجب تحديد الإجراء (action) لهذه الخطوة», `robot_registry.py:69`), and a PATCH of a non-editable or empty field (`robot_registry.py:137`). Those details render under «حساب البوابة», a select that is disabled on edit (`web/src/components/robot/robot-account-field.tsx:55`, error at line 68), so an action or key refusal points at the wrong field and an edit refusal appears under a field the user cannot change; `docs/features/masar-batch.md:68` likewise lists only the account cases. Fix: attach the detail to `account_key` only for the unknown-account / wrong-portal-step refusal on create (on edit keep it `_form`, since the account and step are read-only), send everything else to `_form`; add the key/action 422 cases to `robot-form.test.ts` and update doc line 68.

2. **[nit]** web/src/lib/masar-branch.ts:28 — rule 1.1: `name.length > MAX_MASAR_BRANCH_NAME` counts UTF-16 code units, while the API's limit (`app/services/masar_branch.py` `MAX_NAME = 200`) is applied to Python code points; a name containing astral characters (e.g. emoji) counts twice on the web and is refused even though the API would accept it (the tests use `ف`, a single code unit, so this is not visible). It only over-rejects, never sends an invalid name. Fix: count `[...name].length` (and align the `maxLength={MAX_MASAR_BRANCH_NAME * 2}` hint at `web/src/components/tasks/masar-branch-action.tsx:94`), or add a test with an astral character so the difference is pinned.

3. **[nit]** web/src/lib/masar-branch.test.ts:118 — rule 8.1: `expect(source).not.toMatch(/reason|المرشّحون|candidates/)` greps the component's source text, so an unrelated future comment or identifier containing one of those words breaks the test, while it does not prove the reason is ignored at render time (the same block's key extraction at line 122 also works off source text). Fix: assert the behavior instead — e.g. render `MasarBranchAction` (or assert via `awaitsMasarBranch`) with a `check_result.reason` naming the code and candidates — rather than matching the file contents.

### Notes

- Verified in the installed `@refinedev/core` v5: `IQueryKeys` has `resourceAll` and `useInvalidate` accepts `Array<keyof IQueryKeys>`, and the tasks inbox uses `useInfiniteList` (`web/src/hooks/use-paged-list.ts`), so the `["list"]` → `["resourceAll"]` change in `web/src/app/tasks/task-card.tsx:96` is the right invalidation and is type-checked.
- Backend contract matches the web: `awaitsMasarBranch` uses `BRANCH_MATCH_UNCERTAIN` and `state === "escalated"` as `app/services/masar_branch.py` and `masar_results.py` set them, the trim/collapse matches `confirm_branch`, and `confirmErrorMessage`'s 403/404/409/422 list matches the API; `/tasks/{task_id}/masar-branch`, `MasarBranchConfirm` and `/admin/portal-accounts` are present in `openapi.json` and the generated outputs (`api.d.ts`, `api-contract.ts`, zod schemas) — no rule 6 issue.
- Screenshots in `docs/features/masar-setup/` (including `03`, `07`, `08`, `10`, `12`) contain only demo data (`DEMO-MSR-001`, `DEMO-01`, «فرع تجريبي - العليا», `demo_masar_opener`); nothing under §9.3/§10.4.
- File sizes are within §2.5: `robot-definition-form-fields.tsx` 250 lines, `masar-branch-action.tsx` 115, `RobotDefinitionForm` exactly 60 lines, tests well under 500.
- Handoff `docs/features/masar-batch.md` §5–§6 matches the diff (states, refusals, tests); the only mismatch is the 422 scope in line 68, covered by finding 1. PR-body items (§9.1 MCP verification, §10.3 Claude security review) are not visible in the diff and were not assessed.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a31cce2245b3 on 2026-12-22 09:55._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/lib/robot-form.ts:145 — rule 1.2: on create, every 422 that is not a missing action is rendered under «حساب البوابة» (`{ account_key: cause.message }`), whatever the API refused. Beyond the unknown-account / wrong-portal cases this also catches a refusal about another field the client does not pre-validate (e.g. an unknown `step_key`, an action that does not fit the step, or a 422 raised locally by `apiFetch`'s contract check with `INVALID_INPUT_MESSAGE`), so the detail points at a field that is not the cause; `docs/features/masar-batch.md:68` states the narrower rule. Fix: send the detail to `account_key` only when the refusal can be the account/portal one (e.g. the step's expected accounts exist and disagree with the chosen account's portal, otherwise `_form`), or keep `_form` for anything the heuristic cannot attribute; add a test for the fallback and align line 68.
2. **[nit]** web/src/lib/robot-form.ts:129 — rule 1.1: `needsAction` looks at every row of `step_key` across portals (`matching.every((s) => !s.action)`) and returns false when `steps` has not loaded. If one portal's row for a shared step key carries a default action while the chosen account's portal's row has none, the API's «يجب تحديد الإجراء (action) لهذه الخطوة» is still placed under the account field, and the same happens for any create before the steps list arrives. Fix: resolve the row for the chosen account's portal first (the way `stepAccountMismatch` now does) and treat an empty `steps` list as unknown rather than "has an action".
3. **[nit]** web/src/app/admin/robots/use-robot-form.ts:55 — rule 1.2: `handleChange` clears only the edited field's own error. After a create 422 lands on `account_key` (wrong-portal step) or on `action`, correcting the step — the usual cause — leaves the stale server message under the other field, and `_form` is never cleared (also on `toggleIsActive`). Fix: clear `account_key`, `action` and `_form` when `step_key` (and `account_key`) changes, or clear the server-side errors on any change.
4. **[nit]** web/src/lib/masar-branch.test.ts:112 — rule 8.1: the key-presence test still reads `masar-branch-action.tsx` from disk and regexes `t("masarBranch.…")`, so a comment or refactor containing that pattern breaks it while a non-literal key (`t(checked.error, …)`) is never seen (commit cc4eb79 says "behavior test instead of a source grep"). Fix (optional): export the error-key constants/array and assert on those, or render the dialog in a component test instead of grepping the file.

### Notes
- Contract wiring checks out: `POST /tasks/{task_id}/masar-branch` and `GET /admin/portal-accounts` are in `api-contract.ts` and the generated Zod; `zMasarBranchConfirm.masar_branch_name` is `max(400)`, which matches 200 code points with astral characters (`maxLength = 200 * 2`), and `check_result` is an open record so reading `.code` type-checks.
- The `["list"]` → `["resourceAll"]` change in `task-card.tsx:96` is the right invalidation for the inbox's `useInfiniteList` (`hooks/use-paged-list.ts`).
- The case-page confirm action is shown only when `myOpenTask` picks the task, which for a `robot` step requires `check_result.handoff === true`; the round-1 backend sets it (screenshot 12 shows the hand-off notice), so the case-page entry depends on the API keeping `handoff` on `BRANCH_MATCH_UNCERTAIN` escalations.
- Screenshots inspected: demo/seed data only (`DEMO-MSR-001`, `DEMO-01`, `BW-CASE-000001`, `JED-021 فرع الروضة`, `demo_masar_opener`, «حساب بلدي الرئيسي» / «حساب مسار التجريبي») — nothing under §9.3/§10.4. The handoff's parenthetical (`DEMO-MSR-001`, «فرع تجريبي») just does not mention the case-page screenshot's seed branch.
- Sizes within §2.5 (`masar-branch-action.tsx` 116, `robot-account-field.tsx` 97, `robot-definition-form-fields.tsx` 250, `RobotDefinitionForm` exactly 60 lines); PR-body items (§9.1 MCP verification, §10.3 Claude security review) are not in the diff and were not assessed.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...bee1c7080bc2 on 2026-12-22 10:05._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/features/masar-batch.md:65 — rule 10.2: the §5 table is introduced as covering "add and edit" (line 56), and its `empty` and `failed` rows say the note message appears and "Save disabled". That is only true for a new robot: `canSaveWithAccounts(view, isEdit)` returns `true` on edit (web/src/lib/portal-accounts.ts:31), and `AccountsNote` is rendered only when `!isEdit` (web/src/components/robot/robot-account-field.tsx:67), so on an edit with an empty or failed list there is no note/retry and Save stays enabled. The component's own comment at robot-account-field.tsx:27 ("Loading, a failed list and an empty list each say so") has the same gap (the loading placeholder is shown on edit, the two notes are not). Fix: qualify the `empty`/`failed` rows the way the `loading` row already is ("for a new robot"), and state that on edit the current account stays read-only with no note; or render `AccountsNote` on edit too and adjust the comment to match.

### Notes
- Round-2 items verified fixed: `refusalField` (action via portal-aware `needsAction`, account via unknown-account/`stepAccountMismatch`, else `_form`; edit always `_form` in `errorsFromSave`), `needsAction` restricted to the chosen account's portal row, `clearedErrors` clearing the linked step/account/action messages and `_form`, and `masar-branch.test.ts` now asserting `ar.masarBranch` keys instead of grepping `masar-branch-action.tsx`.
- Contract/backend re-checked: `POST /tasks/{task_id}/masar-branch` (`require("tasks","complete")`, 403/404/409/422), `MAX_NAME = 200` with trim/collapse and `_clean`'s Arabic 422, 409 only for an escalated task whose `check_result.code` is `BRANCH_MATCH_UNCERTAIN` with no request yet — all mirrored by `awaitsMasarBranch`, `checkBranchName`, `confirmErrorMessage`; `GET /admin/portal-accounts` uses the same `robots:manage` as the robots page; generated `zod.gen.ts`/`api-contract.ts` carry the new schemas and routes (no rule 6 issue).
- Sizes are within §2.5: `RobotDefinitionForm` 60 lines, `masar-branch-action.tsx` 116, `robot-account-field.tsx` 97, `robot-form.ts` 181, tests well under 500.
- Screenshots under `docs/features/masar-setup/` were inspected in earlier rounds as demo/seed data only (`DEMO-MSR-001`, «فرع تجريبي», `demo_masar_opener`); not re-inspected here. Nothing under §9.3/§10.4.
- `docs/features/README.md:36` (index row) is also touched; content matches the branch, and whether that shared index row falls under "web's sections of `docs/features/`" (§2.4) is borderline — no change requested. PR-body items (§9.1 MCP verification, §10.3 Claude security review) are not in the diff and were not assessed.
