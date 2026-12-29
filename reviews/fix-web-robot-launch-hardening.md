# Review: fix/web-robot-launch-hardening

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
