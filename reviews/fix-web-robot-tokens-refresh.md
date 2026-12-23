# Review: fix/web-robot-tokens-refresh

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...63f56fa1d47e on 2026-12-23 17:07._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/app/admin/robot-clients/robot-clients.tsx:65 — rule coderabbit: **The Retry banner disappears during its own retry, so the documented spinner never shows.** Retry clears the banner's error state before the request finishes. The banner, its focused Retry button, and its spinner are removed for the whole request. Keep the refresh error in the list state until the next result arrives. <details> <summary>Step by step</summary> 1. The user activates Retry in the banner. Its `onRetry` is `page.reload`. (web/src/app/admin/robot-clients/robot-clients.tsx:67) 2. `reload` dispatches `refresh` and calls `load()`. (web/src/app/admin/robot-clients/use-robot-clients.ts:117) 3. `useLoad`'s `reload` sets the stored key to `""`. The returned `error` is therefore `null` and `loading` is `true` until the request settles. (web/src/hooks/use-load.ts:34-39) 4. `clientListView` passes these values through as `refreshError: null` and `refreshing: true`. (web/src/lib/robot-clients-list.ts, `clientListView`) 5. **The page does not render the banner, so the focused Retry button and its `busy` spinner are removed.** (web/src/app/admin/robot-clients/robot-clients.tsx:65-69) 6. The banner returns only if the refresh fails. Its Retry button is a new element and does not rega
2. **[minor]** web/src/lib/robot-clients-list.ts:50 — rule coderabbit: **The refresh-failed banner says the rows come from a successful load, which is false after a failed first load.** When the first list request fails and the user creates a client, the page shows that one client under the banner. The Arabic text says the shown rows come from the last successful load. No successful load exists, so the banner misstates where the rows came from. Other existing clients are not shown, and the banner gives the user no sign that the list is incomplete. Use wording that does not claim a previous successful load when none exists. The banner must state that the list could not be loaded and that only the clients created on this page are shown. <details> <summary>Step by step</summary> 1. The first list request fails. `loaded.error` is set and `list.base` stays `null`. (web/src/app/admin/robot-clients/use-robot-clients.ts:98, web/src/app/admin/robot-clients/use-robot-clients.ts:101) 2. The header's Add button stays available in every view state. (web/src/app/admin/robot-clients/robot-clients.tsx:45-48) 3. The user creates a client. `createRobotClient` succeeds, then `showToken` calls `onSaved`, which dispatches `saved`. (web/src/app/admin/robot-clients/use-robo

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/robot-clients/09-refresh-failed.png

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...bf5dcdf88872 on 2026-12-23 17:16._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/app/admin/robot-clients/robot-clients.tsx:64 — rule coderabbit: **Keep `RobotClients` within the component size limit.** `RobotClients` now spans Lines 38–98: 61 lines. Reduce it to at most 60 lines, for example by extracting the refresh banner. As per coding guidelines, “a function or component 60.”

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/robot-clients/09-refresh-failed.png

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...4b8ffcc2952c on 2026-12-23 17:23._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
- Generated files not reviewed: docs/features/robot-clients/09-refresh-failed.png
