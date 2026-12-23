# Review: feat/web-renewal-v4

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...df322cfe7368 on 2026-12-22 16:50._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/components/ui/modal.tsx:18 — rule coderabbit: **Restore focus when the dialog unmounts.** The reply-action caller dismisses this dialog by unmounting it (web/src/components/tasks/masar-reply-action.tsx:23). This effect opens the dialog but provides no focus restoration. Removing an open dialog does not run the focus-restoration steps that `dialog.close()` runs. Keyboard users therefore lose the opener’s focus context. ([html.spec.whatwg.org](https://html.spec.whatwg.org/multipage/interactive-elements.html)) Close the dialog before detachment, or capture the opener before `showModal()` and explicitly restore focus when that opener remains connected. Cover Cancel, Escape and completion.
2. **[minor]** web/src/components/tasks/masar-reply-action.tsx:32 — rule coderabbit: **Run completion handling when Escape dismisses an already-recorded reply.** After `already_recorded`, the Close button calls `onDone`, but Escape calls `onClose` through `Modal` (web/src/components/ui/modal.tsx:23). This skips the documented case/list refresh callback (web/src/components/tasks/use-masar-reply.ts:10-13). Pass `repeated ? onDone : onClose` to `Modal`. Keep ordinary cancellation unchanged.
3. **[minor]** web/src/components/tasks/masar-reply-action.tsx:71 — rule coderabbit: **Expose the required state of closure, date and time.** `checkReply` rejects an empty closure or missing date/time (web/src/lib/masar-reply.ts:49-62), but these controls expose no required state. Assistive-technology users do not receive that information before submission. Add `required` or appropriate `aria-required` semantics. Keep the reply text optional. ([w3.org](https://www.w3.org/WAI/WCAG21/Techniques/aria/ARIA2?utm_source=openai)) Based on learnings: “Mark fields that are actually required with required or aria-required.” Also applies to: 83-83, 86-86 <!-- coderabbit-global-learning v1 gid=dedd17b1bd7cdbae scope=protocol -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...b3de4aa3ecf3 on 2026-12-22 16:58._

### Verdict
changes requested

### Findings
1. **[major]** web/src/components/tasks/masar-reply-action.tsx:23 — rule coderabbit: **An open reply dialog can save its reply to a different task.** The dialog keeps the fields entered for the first task. Its submit reads the current `taskId`. If the open Masar task changes while the dialog stays open, the reply can be recorded against the new task. Key the dialog by `taskId` so that its form resets when the task changes. <details> <summary>Step by step</summary> 1. The user opens the reply dialog for task A. (web/src/components/tasks/masar-reply-action.tsx:14-23) 2. The live stream refetches the case. `CaseDetailView` is keyed only by case id, so the case subtree stays mounted when the open task changes. (web/src/app/cases/[id]/case-detail-client.tsx:37) 3. `CaseMasarPanel` passes the new open task id to `MasarReplyAction`. (web/src/components/tasks/case-masar-panel.tsx:31) 4. **`MasarReplyDialog` has no key on `taskId`, so it stays mounted. Its form keeps the values entered for task A.** (web/src/components/tasks/masar-reply-action.tsx:23; web/src/components/tasks/use-masar-reply.ts:17-20) 5. The user saves. `submit` calls `recordMasarReply` with the new `taskId` and the old fields. (web/src/components/tasks/use-masar-reply.ts:30-38) **Expected** — The reply goe

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...3eb099903d77 on 2026-12-22 17:06._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/app/admin/renewal-versions/renewal-versions.tsx:28 — rule coderabbit: **Restore focus after a successful version change.** When a save changes version 3 to 4, this key replaces the entire row. The replacement removes the Save button that opened the dialog. `Modal` cleanup cannot retain focus on that removed button, even if cleanup focuses it before removal. After the replacement, move focus to the saved row's selected radio or another connected control. Keep the existing focus restoration for cancellation.
2. **[minor]** web/src/components/tasks/masar-reply-action.tsx:29 — rule coderabbit: **A stale reply completion can close a newer reply dialog.** If `taskId` changes while a reply request is pending, the earlier request can clear the dialog opened for the new task. The fields typed in that dialog are then lost. `close()` clears `openFor` without checking which task it belongs to. <details> <summary>Step by step</summary> 1. The user opens the dialog for task A. `openFor` becomes `A`. (web/src/components/tasks/masar-reply-action.tsx:24, 28) 2. The user submits. The request for task A is pending. 3. A refresh changes the `task` prop, so `MasarReplyAction` receives `taskId` B. The call site has no `key`, so the same instance stays mounted. (web/src/components/tasks/case-masar-panel.tsx:31) 4. **The dialog for A unmounts because `openFor === taskId` is now false. `openFor` remains `A`.** (web/src/components/tasks/masar-reply-action.tsx:20, 28) 5. The user opens task B. `openFor` becomes `B`, and the dialog for B appears. (web/src/components/tasks/masar-reply-action.tsx:24, 28-30) 6. The request for A settles and calls its `onDone`. That callback runs `close()`, which sets `openFor` to `null` without checking the owner. (web/src/components/tasks/masar-reply-action.tsx:2

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/renewal-v4/01-more-menu-after.png, docs/features/renewal-v4/01-more-menu-before.png, docs/features/renewal-v4/02-versions-after.png, docs/features/renewal-v4/03-versions-confirm.png, docs/features/renewal-v4/04-versions-409.png, docs/features/renewal-v4/05-case-waiting-before.png, docs/features/renewal-v4/05-case-waiting.png, docs/features/renewal-v4/06-reply-future.png, docs/features/renewal-v4/07-reply-refused.png, docs/features/renewal-v4/08-reply-already.png, docs/features/renewal-v4/09-waiting-escalated.png
