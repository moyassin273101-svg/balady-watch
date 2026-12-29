# Review: fix/web-cancel-followups

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: opencode (opencode/deepseek-v4.1-flash-free); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 6: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 6:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

**Extra round (owner decision 2026-12-28):** round 4 of fix/web-cancel-followups, reviewer opencode - round 3 (coderabbit-cli) left 2 majors; finding 1 (a start answered after it was reported missing could start a job and overwrite another job's record) was a real bug, fixed in ffcdd80 and a4c6b98 with tests; finding 2 is closed by that fix. The owner authorized a 4th round by opencode in the conversation.

## Round 4

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a4c6b98862c5 on 2026-12-28 23:21._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:51 — rule 1.1: the duplicate-launch guard runs *after* the API call that re-issues the launch block, so it does not "change nothing". `runRobotAction` awaits `relaunchRobotRun(runId)` (POST `/robot-runs/{id}/launch`) before calling `launchStartedRun`, and `app/services/robots.py` `launch()` → `robot_console.claim_launch()` (only checks `status == "ready"` and `console_id IS NULL`) → `_launch()` → `_new_tokens()` rotates both `callback_token_hash` and `launch_token_hash` and writes `robot_run.launch` to `audit_log`. When the second call is answered `ALREADY_STARTING`, the first, still in-flight `launchWithRobotJs(launch)` continues with its now-invalidated callback token: its UiPath job reports steps/files/result with a token the API refuses (401), the run never moves to `running` and finally expires with `LOCK_TIMEOUT`, after the portal may already have been touched. The commit's claim ("a second launch of a run whose start is still in flight changes nothing") and the test in robot-session.test.ts (which reuses the same `started` object) hide this. Fix: guard before the POST — e.g. export `isLaunching(runId)` from `robot-launch.ts` and check it in `RobotRunActions`/`runRobotAction` before calling `relaunchRobotRun`, so the API call never happens for a run this tab is already starting (or have `launchStartedRun` ignore nothing and never allow a second `/launch` for a start in flight); add a test that asserts `relaunchRobotRun`/the API is not called for the duplicate.

2. **[minor]** web/src/lib/robot-launch.ts:58 — rule 1.1 (and 10.2: `docs/features/case-detail.md` says a job that had already ended by itself "needs no stop and gets no message"): in the cancelled-while-starting path, `stopWithin(launch.process_name)` resolves `false` whenever `stopCurrentProcess` finds no running record, so a job that started and ended (or faulted) before the stop is requested still shows `robot.cancelStopUnsure` ("أُلغي التشغيل في المنصة، ولم يتأكد توقف الروبوت…") and sends the user to check UiPath Assistant for nothing. `cancelRunFromCard` now avoids exactly this with `hasRunningProcess`. Fix: check `hasRunningProcess(launch.process_name)` here too and return `null` when nothing is running, with a test like the one added for the card.

### Notes
- `docs/features/case-detail.md` and `docs/features/robot-console.md` were updated with the change, and the new `robot.launchError.busy`, `robot.launchError.alreadyStarting` and `robotConsole.error.busy` texts are Modern Standard Arabic and correct; the console's `busy` outcome is wired through `ConsoleError`, `take()` and `robot-console.ts` cleanly (robot stays `ok`, beats continue, the run is skipped until recheck).
- The one-job-per-process rule is per tab and keyed by process name only. Two tabs can still launch the same process at once (each tab's `starting`/`running` map is separate), and the backend `/launch`/`reserve` only refuse a run another owner already took, not a second job of the same process on the same PC; that is outside this PR but worth a follow-up.
- `within` in `stopWithin` does not cancel the pending `stopProcess`; `stopping` keeps the name held until the SDK answers, which matches the documented "stays held until the page is reloaded", but the 20 s wait is now also used for stops while `ROBOT_ANSWER_MS`'s comment (robot-console-state.ts:85) still says "a check / a reserve" — worth a one-line comment update.
- robot-js.test.ts:217 is named "leaves the next job stoppable when an older job's stop answers late", but the late answer now arrives before the next start (the busy rule forbids starting while the stop is pending); the name should say so, and the old ordering is no longer testable by design.
- In `cancelRunFromCard`, `hasRunningProcess(name)` confirms only that *some* job of that process is running in this tab, not that it is this run's job; I could not find a reachable path where a different run's job of the same process is live in the same tab at that moment, but it is the one assumption the new doc sentence relied on.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...5f98cdb261c5 on 2026-12-29 00:40._

### Verdict
owner approval

### Reason
Round-4 items 1 (robot-launch guard ordering) and 2 (cancelled-during-start message) fixed in 5f98cdb with tests; /security-review clean; 1012 vitest + eslint/tsc/build/semgrep green; AI review round cap reached; residual below-threshold cancel/launch race deferred to robot-launch concurrency hardening follow-up.

### Approved commits
- 5f98cdb fix(web): a run this tab is already launching gets no second launch request; no stop message for a job that already ended

### Findings
None.

## Round 6

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...1cb8cfb2aa7d on 2026-12-29 11:54._

### Verdict
owner approval

### Reason
Merge of origin/main (#172) into the branch; one doc conflict in robot-console.md resolved with main's text; web checks green on the merged tree

### Approved commits
- 1cb8cfb Merge origin/main into fix/web-cancel-followups

### Findings
None.
