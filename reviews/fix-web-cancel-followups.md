# Review: fix/web-cancel-followups

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...f76957544565 on 2026-12-28 21:11._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:55 — rule coderabbit: Question: Can a supported caller invoke `launchStartedRun` twice with the same ready `run_id` before the first start answers? The second invocation now receives `busy` (web/src/lib/robot-js.ts:109-115). It deletes the shared launch marker and cancels that same run (web/src/lib/robot-launch.ts:46-56). If the first invocation later receives `started`, it finds no cancellation marker and starts a heartbeat session without stopping the job (web/src/lib/robot-launch.ts:48-60). This would cancel the original run while its robot job continues. Check: Inspect the launch callers and their retry or duplicate-click guards. If duplicate delivery is supported, defer the first start, invoke the helper twice with the same run, and complete the second invocation before resolving the first as `started`. Verify that the duplicate does not cancel the original run. A caller guarantee that prevents duplicate invocation would refute this concern. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
