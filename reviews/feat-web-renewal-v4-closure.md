# Review: feat/web-renewal-v4-closure

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...a870746ef00b on 2026-12-22 17:16._

### Verdict
changes requested

### Findings
1. **[major]** web/src/components/tasks/case-masar-panel.tsx:21 — rule coderabbit: **Escalated reply steps lose the manual-reply action.** The API accepts a manual reply for `escalated` reply steps. The panel shows the reply action only when `waiting_ar` is non-null, so an escalated step with a null `waiting_ar` renders no reply action. Pending reply steps remain actionable. Show the reply action for both `pending` and `escalated` reply steps. Do not make action eligibility depend only on the `waiting_ar` text. The API contract must provide an eligibility signal for the step, such as the `waiting_for` field that `docs/features/renewal-v4.md` proposes. The backend and the web panel must agree on that signal.
2. **[minor]** web/src/components/tasks/closure-decision-action.tsx:91 — rule coderabbit: **Set `aria-invalid` on both decision controls, and mark the transfer select as required.** `Field` shows the error as text, but it does not set invalid state on the control it wraps. When the error appears, the transfer select and the reason textarea do not report that they are invalid. Screen reader users hear the error text, but they do not hear that the control is invalid. The transfer select also lacks required semantics. The textarea in the same component already sets `aria-required`. Add `aria-required` to the select so both controls match. Use `aria-required`, not the native `required` attribute, so the form's submit behavior does not change. The error already sits inside the `Field` label, so each control has an accessible association with its error text. Adding `aria-invalid` completes that association. No `aria-describedby` is needed.
3. **[minor]** web/src/components/tasks/masar-branch-action.tsx:91 — rule coderabbit: **Pick error is not announced or linked to the candidate group.** When the user submits without choosing a candidate, the pick error appears. The paragraph has no `id` and no `role`, and the radio group does not reference it. Screen-reader users get no announcement and no programmatic link to the error. The group also does not expose that a choice is required. The free-text field already follows the correct pattern. `BranchNameField` marks its input with `aria-invalid` and points `aria-describedby` at the error text. Apply the same approach to the candidate group. Do not put `aria-invalid` on the `fieldset`, because the `group` role does not support it. Put `required` on the radio inputs so the group exposes that a selection is required. The form uses `noValidate`, so this does not trigger native validation UI.
4. **[minor]** web/src/components/tasks/masar-reply-action.tsx:86 — rule coderabbit: **Custom reply errors are not exposed as invalid on their controls.** When `issues.text` or `issues.when` is set, the textarea, date input, and time input do not set `aria-invalid`. Their `required` attributes do not describe the custom datetime error. The time input sits in its own `Field`, so it has no reference to the datetime error shown under the day input. Screen reader users hear the error when it appears, but they cannot tell which controls are invalid or which error applies to the time field. The closure group in the same component already uses `aria-describedby` and `role="alert"` for its error. Apply the same pattern to the other controls. Set `aria-invalid` on each control from its applicable issue. Give the datetime error a shared `id` and reference it from both the date and time inputs with `aria-describedby`. `Field` in `web/src/components/ui/form-bits.tsx:12-25` does not accept an id for its error element, so that component needs a way to set one. Keep the existing labels and `role="alert"` messages.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png, docs/features/renewal-v4/10-decision-task-before.png, docs/features/renewal-v4/10-decision-task.png, docs/features/renewal-v4/12-transfer-confirm.png, docs/features/renewal-v4/13-cancel-reason.png, docs/features/renewal-v4/14-transfer-409.png, docs/features/renewal-v4/15-branch-before.png, docs/features/renewal-v4/15-branch-candidates.png, docs/features/renewal-v4/16-branch-other.png, docs/features/renewal-v4/17-case-closed-transfer.png

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...72deed20ba8d on 2026-12-22 17:27._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png, docs/features/renewal-v4/10-decision-task-before.png, docs/features/renewal-v4/10-decision-task.png, docs/features/renewal-v4/12-transfer-confirm.png, docs/features/renewal-v4/13-cancel-reason.png, docs/features/renewal-v4/14-transfer-409.png, docs/features/renewal-v4/15-branch-before.png, docs/features/renewal-v4/15-branch-candidates.png, docs/features/renewal-v4/16-branch-other.png, docs/features/renewal-v4/17-case-closed-transfer.png

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...6b93d2ae674a on 2026-12-22 17:34._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/components/tasks/closure-decision-action.tsx:70 — rule coderabbit: **A removed transfer target can still be submitted.** The branch list can refresh while the transfer dialog is open. If the selected branch leaves the list, the select shows "pick a target" and the confirmation notice disappears. The submit path still uses the stored `targetId`, so the request sends the branch the user can no longer see. Build the submitted target from the current `target` instead. A removed selection then fails validation locally. The backend contract described in the hook's doc comment rejects out-of-scope or inactive targets. In that case the user usually sees an API error rather than a completed transfer. The mismatch still makes the confirmation step misleading.
2. **[minor]** web/src/components/tasks/use-task-dialog.ts:12 — rule coderabbit: **A stored dialog reappears when its task is shown again.** The hook keeps the last opened dialog after the task changes. If the task changes from A to B and then back to A, `value` returns A's old dialog without an `open` call. The hook's documentation says `value` is null once the task changes, so this return to A breaks that contract. The case page refreshes in place, so the owner stays mounted across these changes. Clear the stored dialog when `taskId` changes, so a dialog opened for one task never reappears when that task is shown again. <details> <summary>Step by step</summary> 1. The case page refreshes in place, so the owner stays mounted while the task changes. (web/src/lib/task-dialog.ts:3-4) 2. The user opens a dialog for task A. The state becomes `{ taskId: 1, value }`. (web/src/components/tasks/use-task-dialog.ts:13) 3. The task changes to B. `dialogFor` returns null, but the stored state is kept. (web/src/lib/task-dialog.ts:9-11; web/src/components/tasks/use-task-dialog.ts:10) 4. The task changes back to A. `dialogFor(state, 1)` returns the stored value. **Nothing clears the state when the task changes.** (web/src/components/tasks/use-task-dialog.ts:10-12) **Expected*

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png, docs/features/renewal-v4/10-decision-task-before.png, docs/features/renewal-v4/10-decision-task.png, docs/features/renewal-v4/12-transfer-confirm.png, docs/features/renewal-v4/13-cancel-reason.png, docs/features/renewal-v4/14-transfer-409.png, docs/features/renewal-v4/15-branch-before.png, docs/features/renewal-v4/15-branch-candidates.png, docs/features/renewal-v4/16-branch-other.png, docs/features/renewal-v4/17-case-closed-transfer.png
