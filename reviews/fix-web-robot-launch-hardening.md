# Review: fix/web-robot-launch-hardening

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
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
