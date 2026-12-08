# Review: feat/web-robot-registry

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...eb431dfe772d on 2026-12-08 11:16._

### Verdict
`changes requested`

### Findings
1. **[major]** web/src/components/robot/robot-definitions-table.tsx:101 — rule 1.1: The Edit link goes to `/admin/robots/${d.key}`, but the diff adds no `[key]` route. Only `/admin/robots/page.tsx` is added. Every Edit click lands on a 404. `RobotsManagePage` also has `editingKey` state and an `editing` lookup that nothing sets, so the form's edit mode is unreachable. Fix: replace the `Link` with a button that calls an `onEdit(key)` prop. Have the page call `setEditingKey(key); setShowForm(true)`. Or add the route.

2. **[major]** web/src/components/robot/robot-definitions-table.tsx:31-45 — rule 1.1: The header and body columns don't line up. The header has 8 mapped columns, plus contractWarning and a second "action" column, which is 10 in total. Header order is name, process, action, step, account, versions, status. The body order is `key`, `display_name_ar`, `process_name`, `action`, `step_key`, `account_key` and so on. So the "name" column shows the key, the "process" column shows the Arabic name, and so on. The "action" column title is used twice, once for the action and once for the Edit button. Fix: add a key column or fix the order so headers match the cells. Use a distinct header for the Edit column.

3. **[major]** web/src/components/robot/robot-definition-form.tsx:97-105 — rule 1.1: Edit mode silently drops changes. The PATCH only sends `display_name_ar`, `process_name` and `is_active`. The create form also shows `step_key`, `action` and `account_key` as editable in edit mode, and the API says those can't change. A user's edits to them are ignored, and the form closes as if saved. Fix: disable those fields when `isEdit`, like the key field.

4. **[major]** web/src/components/robot/robot-definition-form.tsx:33 — rule 1.1: Create sends the whole `form` as the POST body. An empty `action` is sent as `""`, which the API schema's enum rejects with a 422. The `action` dropdown is labelled "optional" ("الإجراء الافتراضي للخطوة (اختياري)"). The API's "no action" 422 also means the default is only used when the field is omitted. Fix: omit `action` when it is empty. Also stop sending `is_active` on create, or keep it deliberately.

5. **[major]** web/src/components/robot/robot-definition-form-fields.tsx (whole file, 268 lines of mostly components) and web/src/app/admin/robots/page.tsx:15-135 — rule 2.5: `RobotsManagePage` is about 120 lines, which breaks the 60-line limit for a component. `RobotDefinitionForm` is about 150 lines. `RobotDefinitionsTable` is about 100 lines. `RobotDefinitionFormFields` repeats `form` and `onChange` through 6 sub-components. Fix: split into hooks and smaller components. Move the data loading into a `useRobotDefinitions` hook and the submit logic into a `useRobotForm` hook. Split the table into a header and a row component.

6. **[major]** web/src/app/admin/robots/page.tsx:23-47 — rule 1.2: The data fetch runs even when the user lacks `robots:manage`, so non-admins trigger 403 calls. The `error` state is set but a non-admin sees "not authorized" instead. While `status === "loading"` the effect still runs without a user. Fix: skip the fetch unless `canManage` is true. Add `canManage` to the effect dependencies.

7. **[minor]** web/src/components/robot/robot-definitions-table.tsx:24 — rule 1.1: The refresh button calls `window.location.reload()`, which reloads the whole app. Fix: pass an `onRefresh` callback that refetches.

8. **[minor]** web/src/components/robot/robot-definition-form.tsx:66-70, 117-132 — rule 1.1: In edit mode, `RobotDefinitionForm` reads `process_name` through `checkRobotJs` and can overwrite it. It also calls `setSubmitting(false)` after `onSave`, on a component the parent has unmounted. In the empty-patch branch it returns without resetting `submitting`. Fix: reset state in a `finally`, guarded against unmount.

9. **[minor]** web/src/components/robot/robot-definition-form.tsx:134-152 — rule 1.1: The form has a "back" link to `/admin/robots`, which is the page the form is already on, plus a separate close button. The close button reuses `app.closeMenu` as its label, which is the wrong string. Fix: remove the duplicate link, and add a proper label key for it.

10. **[minor]** web/src/app/admin/robots/page.tsx:78-85 — rule 1.1: The page header icon is `Plus`, the same icon as the add button. The add button has `size-4 mr-2` and no flex container. `mr-2` is not RTL-safe in this Arabic RTL app, and the same applies to `ml-1` and `text-right` in the table. Fix: use `me-*`/`ms-*` and `text-end`, add `inline-flex gap-2` to the button, and use a `Settings` icon in the header.

11. **[minor]** web/src/app/admin/robots/page.tsx and nav.ts:26 — rule 2.4: The route is `/admin/robots` but the existing `/admin` sidebar item will also match it as active, depending on how the nav marks active items. Check that the nav doesn't highlight two items.

12. **[nit]** web/src/components/robot/robot-definitions-table.tsx:73 — rule 7.2: The status pill uses `animate-pulse` and a `Clock` icon at `size-2`, which is hard to read. The `AlertTriangle` and `Clock` are fine, but `ArrowRight` is the wrong direction for RTL.

### Notes
- The diff touches `web/src/types/api.d.ts`, which is generated and exempt from the size rule. AGENTS.md says OpenCode never edits `openapi.json`. Confirm `api.d.ts` was regenerated from the current `openapi.json` and not hand-edited. It also adds the SSE event types (`AgentStepStreamEvent` and others), which belong to a different change.
- There are no tests for the new page, form or table. Rule 8.1 covers new behavior. Check how `web/` is tested in this repo, and add at least a form-submission test.
- I reviewed from the diff and the checklist only. I did not run lint or the build.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...ebe3665bb8e1 on 2026-12-08 11:28._

### Verdict
`changes requested`

### Findings
1. **[major]** web/src/app/admin/robots/use-robots-manage-page.ts:13-40 — rule 1.1/1.3: the page shows stale and wrong data after a save. `remoteDefinitions` is fetched once and never refreshed. Saved or edited definitions go into `localAdditions` and are appended to `remoteDefinitions`. After an edit, the table shows two rows for the same key, because the old remote row stays and the edited one is appended. Both rows share the same React `key`, and `editing = definitions.find(...)` returns the old remote row first. Re-editing then starts from stale values, and the PATCH diff is computed against them. Fix: have `useRobotDefinitions` return a `reload()` or `setDefinitions`. After a save, merge by key into the single list, or refetch. Drop `localAdditions`.

2. **[major]** web/src/app/admin/robots/page.tsx:73 — rule 1.1: the table's Refresh button does nothing, because `onRefresh={() => {}}`. The button is user-visible and misleading. Fix: wire it to the reload function from finding 1, or remove the button.

3. **[major]** web/src/app/admin/robots/use-robot-form.ts:56-62 — rule 1.1: the edit patch compares `form.process_name !== definition?.process_name`. In the robotJs-available branch, the `<select>` offers an empty first option. Choosing it sends `process_name: ""` (a 422), and the 422 is not surfaced as a field error. On create, `process_name` has no client-side validation at all. Also, `FormErrors` fields (`key`, `step_key`, `process_name`...) are never populated. The 409/422 `detail` from the server is shown only as a generic `_form` message. Fix: validate required fields before submit, and map `ApiError` statuses to the field errors. The unused `robot.manage.error.duplicate` and `generic` i18n keys suggest this was intended.

4. **[major]** web/src/components/robot/robot-definition-form-fields.tsx:1-277 and robot-definitions-table.tsx — rule 2.5: `robot-definition-form-fields.tsx` is 277 lines, which is under 300. `RobotDefinitionFormFields` and the other components are each under 60. No violation there. However, the `onChange` handler is typed `(field: string, value: string)`, and the hook writes `[field]: value` into typed state. A typo in a field name would compile and silently add a key. Fix: type `field` as `keyof Pick<RobotFormState, ...string fields>`. Downgraded to minor.

5. **[minor]** web/src/lib / use-robot-form.ts:3 — rule 1.2: errors are shown from `cause.message` with no Arabic fallback mapping. If the server returns an English or technical message, it reaches the user. Fix: show the Arabic `detail` from the API, or fall back to `t("robot.manage.error.generic")`. The hooks also hardcode Arabic strings (`use-robot-definitions.ts:27`, `use-robot-form.ts:90`) instead of using i18n keys.

6. **[minor]** web/src/components/robot/robot-definition-form.tsx:36-43 — rule 1.1: the form renders a "Back" `<Link href="/admin/robots">` that navigates to the page you are already on, next to a separate close button. It is redundant and does not close the form. Fix: remove it, or make it call `onCancel`.

7. **[minor]** web/src/components/robot/robot-definition-form.tsx:30 and page.tsx:61-90 — rule 1.1: switching between "add" and "edit" while the form is open keeps stale state. `useRobotForm` initialises its state from `definition` only once, and the form has no `key`. Clicking Edit on another row, or Add after Edit, leaves the old values in the fields. Fix: render `<RobotDefinitionForm key={editingKey ?? "new"} .../>`.

8. **[minor]** web/src/app/admin/robots/use-robot-form.ts:58 — rule 1.1: when editing, the form is not reset to the server state if a PATCH fails. `setSubmitting(false)` is set in `catch` and again after the `try`, which is redundant but harmless. In the no-change case, the `return` inside `try` skips `setSubmitting(false)`; the form is closed immediately, so this is fine.

9. **[minor]** web/src/components/robot/robot-definitions-table.tsx:48 — rule 1.1: the `contractWarning` column shows a fixed i18n label rather than `d.contract_warning`, which is the Arabic text the API provides. The server's detail is lost. Fix: show `d.contract_warning`.

10. **[nit]** web/src/components/robot/robot-definitions-table.tsx:110 — the inactive badge uses `<span className="size-2 text-muted">` with no background, so it renders as an empty box. Also, the `ArrowRight` icon on the Edit button does not flip in RTL.

11. **[nit]** web/src/app/admin/robots/use-robots-manage-page.ts:35 and the i18n file — `robot.manage.subtitle` and several other keys are unused. The returned `user`, `editingKey` and `status` extras are also unused.

12. **[nit]** web/src/components/robot/robot-definition-form-fields.tsx:60 etc. — the labels have no `htmlFor`/`id` association with their inputs (only the checkbox does), which is an accessibility gap.

### Notes
- I did not find backend files in the diff, so the ownership boundary is respected. `api.d.ts` is regenerated (exempt from the size rule), and no test files were added for the new page or hooks. The checklist's rule 8.1 asks for tests, but I could not confirm what the web test conventions are.
- The nav `exact` flag fix for `/admin` vs `/admin/robots` looks correct.
- Finding 4 was written while drafting and is a minor type-safety point, not a size violation.
- Findings 1 to 3 are the ones that block approval. The rest can follow in a fix round.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...433693a3cae6 on 2026-12-08 11:35._

### Verdict
changes requested

### Findings
1. **[major]** web/src/app/admin/robots/page.tsx:73 (with use-robots-manage-page.ts) — rule: UI behaviour/correctness. The table's `onEdit={setEditingKey}` only sets the key. The form renders only when `showForm` is true, and nothing sets it on edit. The "تعديل" button therefore does nothing, and the whole edit flow (PATCH, is_active toggle) is unreachable. Fix: pass an `onEdit` handler that calls `setEditingKey(key)` and `setShowForm(true)`, ideally exposed as `startEdit` from the hook.
2. **[major]** web/src/app/admin/robots/page.tsx:25, use-robot-form.ts:51 — rule: code rules (function ≤ 60 lines). `RobotsManagePage` is about 85 lines and `useRobotForm` about 125 lines, both well over the 60-line limit that the pre-commit hook enforces. Fix: split `useRobotForm` into state, validation and submit helpers (build the create body and patch as pure functions). Move the header and the not-authorized block out of the page component.
3. **[minor]** web/src/components/robot/robot-definitions-table.tsx:44 / web/src/i18n/ar.json — i18n. The table uses `robot.manage.columns.contractWarning`, but ar.json defines `robot.manage.contractWarning` and has no `columns.contractWarning`. The column header will render as the raw key. `robot.manage.subtitle` is unused. Fix: add the key under `columns` and render or remove the subtitle.
4. **[minor]** web/src/app/admin/robots/use-robot-form.ts:28-35, 58, use-robot-definitions.ts:27 — i18n. Validation labels and messages, and the load-error fallback, are hardcoded Arabic strings, although `t` is available and the keys belong in ar.json. Fix: move them to i18n keys.
5. **[minor]** web/src/app/admin/robots/use-robot-form.ts:112 — error mapping. Any 409 is attached to the `key` field. On PATCH the key is disabled, and the 409 is about the process or step conflict, so the message is shown under the wrong field. Fix: show it as `_form` only when `isEdit`, or when the server message is not a duplicate key.
6. **[minor]** web/src/app/admin/robots/use-robots-manage-page.ts:11 — hooks fetch `/admin/robot-definitions` and `/admin/robot-steps` before the `canManage` check. A user without `robots:manage` triggers 403 calls and a Robot JS check. Fix: skip fetching until `canManage` is true.
7. **[minor]** web/src/app/admin/robots/use-robot-definitions.ts:40 — the `useEffect` calls `load` without listing it in its dependencies, which `react-hooks/exhaustive-deps` flags. `reload` drops the cancel function, so overlapping reloads can race. Fix: make `load` a `useCallback` and keep a request counter or ref.
8. **[nit]** robot-definition-form-fields.tsx ProcessField — when Robot JS is available and the saved `process_name` is not in `processNames`, the select shows blank while the state still holds the value. Fix: include the current value as an option.
9. **[nit]** robot-definitions-table.tsx:84 — the inactive status dot (`size-2 text-muted`) has no background, so it is invisible. The active dot pulses in every row. Fix: use `bg-muted`, and drop `animate-pulse`.
10. **[nit]** web/src/app/admin/robots/page.tsx:30,38 — the loading and not-authorized states use `min-h-dvh` inside the app shell, which makes the page overflow. Fix: use plain padding.

### Notes
- I could not confirm that `robots:manage` is in `app/authz.py` POLICY or that `openapi.json` matches the regenerated `api.d.ts`. Both are outside this diff, so the author should verify them.
- The `api.d.ts` changes include unrelated stream-event and contract-version schemas, which is fine if they come from the regenerated contract.
- No tests were added for the new form and hook logic, such as validation, the no-op patch, and 409 handling.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...7c4ae04874f1 on 2026-12-08 12:01._

### Verdict
owner approval

### Reason
Round 3 majors fixed by Claude 7c4ae04 (edit form opens, functions under 60 lines); rounds 1-2 re-checked; reviewed by owner

### Approved commits
- 7c4ae04 fix(web): open the edit form and split robot management into small functions

### Findings
None.
