# Review: fix/web-robot-launch-hardening

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: coderabbit-cli (coderabbit-cli); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...5306fb580426 on 2026-12-29 21:52._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:76 — rule coderabbit: Question: If the first stop attempt for cancelled run A fails, A's job ends, and another job of the same process starts before the retry, can the retry stop the replacement job? This path delegates the stop to `stopJobOfCancelledRun` at web/src/lib/robot-launch.ts:76. The documented retries introduce another opportunity for the process name to refer to a different job. Check: Inspect `stopJobOfCancelledRun` and the shared retry implementation in `web/src/lib/robot-session.ts`. Confirm that they retain A's original job record and compare its identity before every attempt. A focused test should end A and start the replacement during the retry delay, then confirm that no further `stopProcess` call targets that process. Re-reading the current job by process name would not preserve A's identity. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->
2. **[major]** web/src/lib/robot-launch.ts:108 — rule coderabbit: Question: If run A owns the session when cancellation starts, and run B starts a different process before cancellation returns, can `endSessionOfCancelledRun(A)` still find and stop A without ending B's session? The cancellation request waits at web/src/lib/robot-launch.ts:106. The stop helper receives only A's ID after that wait at web/src/lib/robot-launch.ts:108. This caller no longer retains the previous session. Check: Inspect session replacement in `startRobotSession` and lookup in `endSessionOfCancelledRun` in `web/src/lib/robot-session.ts`. Delay A's cancellation response, start B, then accept A's cancellation. Confirm that A receives its stop request and B keeps its session and heartbeats. Looking up only the current session would leave A running. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...c146194519e0 on 2026-12-29 21:58._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-action.ts:50 — rule coderabbit: Question: If the platform accepts cancellation but Robot JS refuses all three stop attempts, does the session publish the cancelled run's ID through `getStopUnsureRun`? This change removes the action's stop-failure warning. The card now depends on that session value to show `robot.cancelStopUnsure` (`web/src/components/robot/robot-run-card.tsx:43`, `web/src/components/robot/robot-run-card.tsx:60-63`). If the session does not publish the ID, the robot can continue without this warning. Check: Inspect `cancelRunFromCard` in `web/src/lib/robot-launch.ts` and the stop-retry completion path in `web/src/lib/robot-session.ts`, which were not supplied. Accept the API cancellation and refuse every stop attempt. Confirm that the action finishes and `getStopUnsureRun` returns the cancelled run's ID until its job ends. This checks the replacement warning path documented at `docs/features/case-detail.md:192-200`.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...8d5df300f248 on 2026-12-29 22:06._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:76 — rule coderabbit: Question: If cancellation succeeds during startup and all later stop attempts fail, does the card display `robot.cancelStopUnsure` without an active session? This path starts background cleanup and returns `null` immediately (web/src/lib/robot-launch.ts:74-77). The cleanup can set `stopUnsure` while `getRobotSession()` remains `null` (web/src/lib/robot-session.ts:139-141). Check: Inspect `web/src/hooks/use-robot-session.ts` and `web/src/components/robot/robot-run-card.tsx`. Confirm that they observe `getStopUnsureRun()` independently of the current session. Exercise cancellation during startup, resolve startup successfully, and refuse all stop attempts. The cancelled run's card must display the warning without another render-triggering action. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

**Extra round (owner decision 2026-12-30):** round 4 of fix/web-robot-launch-hardening, reviewer coderabbit - round 3 (coderabbit-cli) left 1 major as a question the code answers (the unsure-stop message is read from the store independently of the session, and subscribers are notified); its only gap, a test of that notification for a run cancelled while starting whose stops all fail, is added in d996819 with no behaviour change. The owner authorized a fourth and final round in the conversation.

## Round 4

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...d996819a3098 on 2026-12-30 00:22._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-js.ts:151 — rule coderabbit: Question: If cancelled job A still runs after all stop attempts fail, does completion of an unrelated job B preserve A's `robot.cancelStopUnsure` warning? Line 151 notifies subscribers for every job completion without identifying the completed job. The documented warning must remain until A ends or another launch clears it (docs/features/case-detail.md:195-198). Check: Inspect the `subscribeRobotJobs` callback in `web/src/lib/robot-session.ts`. Start B on a different process before A's warning appears. Then end B while A still runs, without another launch. A's warning must remain. End A and confirm that its warning clears. This distinguishes job-specific cleanup from clearing the warning on any completion. The omitted implementation could not be retrieved at the reviewed revision.
2. **[major]** web/src/lib/robot-launch.ts:107 — rule coderabbit: **Retain the cancelled run’s job if its session appears during the cancellation request.** The `before` snapshot cannot identify a session created and replaced while `cancelRobotRun` is pending. The accepted cancellation can then leave that run’s job running without heartbeats. <details> <summary>Step by step</summary> 1. Run 7 is still starting. Its cancellation captures `before = null` and waits for the API response. (web/src/lib/robot-launch.ts:107-108) 2. Run 7 starts before that response. Its cancellation mark is not set, so it gets a session. (web/src/lib/robot-launch.ts:74-90) 3. Run 8 starts another process and replaces run 7’s session. (web/src/lib/robot-session.ts:169-176) 4. **The accepted cancellation passes the original null snapshot to cleanup.** (web/src/lib/robot-launch.ts:109-110) 5. Cleanup sees run 8 as current and returns because `before` is null. Run 7’s job receives no stop request. (web/src/lib/robot-session.ts:102-105) **Expected** — Stop run 7’s job and preserve run 8’s session. **From code** — Preserve run 8’s session, but leave run 7’s job running. </details> Retain a per-run job reference across the pending cancellation, including sessions created during
3. **[major]** web/src/lib/robot-session.ts:164 — rule coderabbit: Question: Can `runningJobOf` return a replacement job before a cancelled launch’s continuation runs? The continuation calls `stopJobOfCancelledRun` after `launchWithRobotJs` resolves. That helper captures whichever job currently owns the process name, not an identity returned by the launch. If the original job has ended and another job now owns that name, cancellation could stop the replacement. (web/src/lib/robot-launch.ts:72-76, web/src/lib/robot-session.ts:150-165) Check: Inspect `launchWithRobotJs` and job notifications in `web/src/lib/robot-js.ts` at the reviewed revision. Check whether the original job can end and a replacement can start before the awaiting caller resumes. A focused test must verify that cancellation does not stop the replacement job. A guarantee that this ordering cannot occur would refute the concern. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...f0632750df6a on 2026-12-30 08:10._

### Verdict
owner approval

### Reason
Bug 2 fixed in f063275: robot-session saves each run's task by run id (not a before-snapshot), so an accepted cancel finds its target regardless of session replacement, closing the session-replacement class (also closed a second open case + an old round-1 test). 1068 vitest + eslint/tsc green, build compiled, /security-review clean, semgrep clean, openapi + generated types + deps unchanged. Round cap reached; adjacent card-run-button race (unverified reachability) + minor retry/memory notes deferred to PR2.

### Approved commits
- f063275 fix(web): an accepted cancel finds the run's job by run id, whichever run holds the tab's session

### Findings
None.
