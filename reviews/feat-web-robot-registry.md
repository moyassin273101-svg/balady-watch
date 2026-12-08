# Review: feat/web-robot-registry

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
