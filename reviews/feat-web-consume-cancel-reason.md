# Review: feat/web-consume-cancel-reason

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: coderabbit-cli (coderabbit-cli); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...d826f23bf349 on 2026-12-29 12:29._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-session-reason.test.ts:72 — rule coderabbit: Question: Does the real `sendHeartbeat` return `"cancelled"` for HTTP 409 with `code: "run_cancelled"` before it handles other 409 responses? This test supplies `"cancelled"` directly. If the adapter still returns `"stopped"`, cancellation from another browser will stop heartbeats but leave the robot process running. Check: Inspect `sendHeartbeat` in `web/src/lib/robot.ts` and its adapter tests. Neither file is supplied. Confirm that `run_cancelled` returns `"cancelled"`, while the other terminal codes, a code-less 409, and a 404 retain `"stopped"`.
2. **[major]** web/src/lib/robot.ts:65 — rule coderabbit: Question: Does the production heartbeat error path populate `ApiError.code` with exactly `"run_cancelled"` for a cancelled run? If the backend or `apiFetch` does not preserve that value, Line 66 returns `"stopped"`. The session then ends without stopping the process. The test at `web/src/lib/robot.test.ts:75` constructs `ApiError` directly and does not check this boundary. Check: Inspect the heartbeat endpoint response, `apiFetch`, and `ApiError`. Pass the actual cancellation response through the transport and confirm that `sendHeartbeat` returns `"cancelled"`.
3. **[major]** web/src/lib/robot-session.ts:56 — rule coderabbit: Question: If `stopCurrentProcess` rejects before stopping the cancelled process, can the user detect and retry the failed stop? `web/src/lib/robot-session.ts:54` clears the session and heartbeat timer. `web/src/lib/robot-session.ts:42` converts the rejection to `false`, but Line 56 discards that result. The process could remain active without another stop attempt. Check: Inspect `stopCurrentProcess` and the session subscribers. Confirm whether another path reports the failure and permits recovery. A rejected stop that leaves the process running with no recovery path confirms the concern.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...aa02708f9767 on 2026-12-29 12:35._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-session.ts:69 — rule coderabbit: Question: Can a retry stop a replacement job? Suppose run 7's stop fails, its job finishes during the delay, and run 8 launches the same process before the next iteration. The loop checks only `processName` before sending another stop (web/src/lib/robot-session.ts:69-72). If the helpers now select run 8's job, the old cancellation stops the new run. Check: Inspect `hasRunningProcess`, `stopCurrentProcess`, and launch exclusion in `web/src/lib/robot-js.ts`. Confirm whether exclusion lasts throughout this retry loop, including after the original job finishes. A focused test should finish run 7 during the retry delay, launch run 8 with the same process name, and verify that no stop reaches run 8. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->
2. **[minor]** web/src/lib/robot-session.ts:75 — rule coderabbit: **Prevent an old stop task from restoring a cleared warning.** `startRobotSession` clears `stopUnsure`, but an earlier `stopCancelled` task can overwrite that reset after its awaits. <details> <summary>Step by step</summary> 1. Run 7 receives `"cancelled"`. Its stop fails, so `stopCancelled` waits before retrying. (web/src/lib/robot-session.ts:59, web/src/lib/robot-session.ts:69-72) 2. Run 8 starts with the mock provider. `startRobotSession` clears `stopUnsure`; this does not settle run 7's pending cleanup. (web/src/lib/robot-session.ts:80-89) 3. **Run 7's cleanup later exhausts its attempts and publishes `stopUnsure = 7`.** (web/src/lib/robot-session.ts:74-76) **Expected** — The next launch keeps the previous warning cleared. **From code** — The old warning reappears after that launch. </details> Capture a launch generation for the stop task. Publish its warning only if no later session has started. Keep this notification check separate from the required process cleanup. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...566f4fc8ca8c on 2026-12-29 12:42._

### Verdict
changes requested

### Findings
1. **[major]** docs/features/case-detail.md:190 — rule coderabbit: Question: If run 7's heartbeat is pending when its job ends and run 8 starts the same process, can a late `run_cancelled` response stop run 8 or clear run 8's session? The required job isolation is documented at docs/features/case-detail.md:196-197, but `robot-session.ts` is not supplied. Check: Inspect the heartbeat completion handler in `web/src/lib/robot-session.ts`. Hold run 7's heartbeat pending, start run 8 after run 7's job ends, then resolve the old heartbeat as cancelled. Confirm that run 8 keeps its session and receives no stop request.
2. **[major]** web/src/lib/robot-session.ts:79 — rule coderabbit: Question: Can a delayed stop confirmation terminate a later job of the same process? A cancellation heartbeat can start a stop request at web/src/lib/robot-session.ts:79. While its consent prompt remains open, the original job can end and the console can start another job. The identity check prevents another attempt, but it cannot withdraw the pending request. Check: Inspect `stopCurrentProcess` and the pinned UiPath SDK's `stopProcess` implementation. Confirm whether the pending request targets the original job or whichever job runs when consent arrives. A focused check should end job A, start job B of the same process, then approve A's pending stop. Job B must remain running. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->
3. **[minor]** web/src/i18n/ar.json:309 — rule coderabbit: **Do not increase this oversized file's line count.** The supplied file reaches Line 1387. These six added lines increase a file that already exceeds the 300-line limit. Reduce its line count while retaining the translation keys, or obtain an explicit exception. As per coding guidelines: “File size: 300 lines (tests 500), a function 60; oversized files only shrink.”

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

**Extra round (owner decision 2026-12-29):** round 4 of feat/web-consume-cancel-reason, reviewer coderabbit - round 3 (coderabbit-cli) left 2 majors as questions and 1 minor, none an open bug; the sequence of finding 1 (a late run_cancelled answer about the previous run) is now locked by a test in 0120dff, with no behaviour change. The owner authorized a fourth and final round in the conversation.

## Round 4

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...0120dfffbc96 on 2026-12-29 13:45._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...03527ceec187 on 2026-12-29 19:32._

### Verdict
owner approval

### Reason
Panel bug fixed in 03527ce: the case panel's cancelled final-state now routes through the session stop path (stop process once, then end session) instead of pre-empting it. 13 panel-level tests, 1058 vitest + eslint/tsc/build green, /security-review clean, semgrep clean, openapi + generated web types unchanged. Round cap reached; wait-for-stop-confirmation deferred to a post-device-test hardening follow-up.

### Approved commits
- 03527ce fix(web): the case page stops the robot of a run it sees cancelled, instead of only ending the tab's session

### Findings
None.
