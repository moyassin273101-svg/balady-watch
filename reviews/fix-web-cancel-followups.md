# Review: fix/web-cancel-followups

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...f76957544565 on 2026-12-28 21:11._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:55 — rule coderabbit: Question: Can a supported caller invoke `launchStartedRun` twice with the same ready `run_id` before the first start answers? The second invocation now receives `busy` (web/src/lib/robot-js.ts:109-115). It deletes the shared launch marker and cancels that same run (web/src/lib/robot-launch.ts:46-56). If the first invocation later receives `started`, it finds no cancellation marker and starts a heartbeat session without stopping the job (web/src/lib/robot-launch.ts:48-60). This would cancel the original run while its robot job continues. Check: Inspect the launch callers and their retry or duplicate-click guards. If duplicate delivery is supported, defer the first start, invoke the helper twice with the same run, and complete the second invocation before resolving the first as `started`. Verify that the duplicate does not cancel the original run. A caller guarantee that prevents duplicate invocation would refute this concern. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...62e6e2a8ee00 on 2026-12-28 21:17._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-js.ts:110 — rule coderabbit: Question: If the console reserves run B while a browser-launched job holds the same process, does the console clear its in-flight start state after receiving `busy`? This input now returns `busy` at web/src/lib/robot-js.ts:110 instead of attempting another start. If the console retains that state, it could block all later reservations. Check: Inspect the start-result handler in `web/src/lib/robot-console.ts`. Hold the browser job open, deliver a ready run for the same process, and check that the console shows the busy error and releases its local start slot. Then end the browser job and check that the console can reserve another run. The consumer source was not supplied and could not be retrieved at the reviewed revision.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...d9fbc771f3e9 on 2026-12-28 21:26._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-js.ts:115 — rule coderabbit: **Do not release the start lock while the SDK continuation can still start a job.** `withMissingComponents` can return `"missing"` before its `call()` completes. This `finally` then permits another start of the same process. The pending SDK continuation can still start its job and overwrite the replacement job's `Running` record. <details> <summary>Step by step</summary> 1. Start A waits for `getProcesses()` (web/src/lib/robot-js.ts:124). 2. A `missing-components` event resolves the race as `"missing"` (web/src/lib/robot-js.ts:180-185). 3. **The lock is cleared although A's SDK call remains pending.** Start B can now start the same process (web/src/lib/robot-js.ts:110-115). 4. A's `getProcesses()` resolves. A starts another job and replaces B's record (web/src/lib/robot-js.ts:124-134). 5. A ends while B still runs. A deletes the only record, so `stopCurrentProcess` returns `false` for B (web/src/lib/robot-js.ts:129-130, web/src/lib/robot-js.ts:157-159). **Expected** — No two live, unstopped jobs share this process name. **From code** — Both jobs can start, and the new per-job tracking can lose the still-running job. </details> Keep the name reserved until the underlying operation s
2. **[major]** web/src/lib/robot-launch.ts:96 — rule coderabbit: Question: Does `hasRunningProcess(processName) === false` prove that the process has ended, rather than that Robot JS has lost its tracking state? After a successful launch, this branch skips the stop and returns `null`. If an active process can become untracked, cancellation leaves that process running without a warning. Check: Inspect `hasRunningProcess` and the process-registry cleanup paths in `web/src/lib/robot-js.ts`. Confirm that every path which removes tracking also confirms termination. If tracking can disappear while execution continues, preserve the unconfirmed-stop result instead of returning `null`. <!-- coderabbit-global-learning v1 gid=47c6de1a6cf86d00 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
