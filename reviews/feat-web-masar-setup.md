# Review: feat/web-masar-setup

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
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
