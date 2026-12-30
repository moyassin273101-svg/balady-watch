# Review: fix/web-robot-launch-hardening-2

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...14dad97da7bd on 2026-12-30 09:35._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-js.ts:143 — rule coderabbit: Question: If Robot JS accepts a stop but never settles the job’s `finished` promise, does the retained lock prevent every later start of this process until reload? The local guard permits another start once `held.taken` is true (`web/src/lib/robot-js.ts:99-102`). The new lock remains held until `finished` settles (`web/src/lib/robot-js.ts:143-144`). This could disable the console’s documented 10-second recovery path (`docs/features/robot-console.md:171-174`, `docs/features/robot-console.md:278-280`). Check: Inspect `acquireProcessLock` and the stop handler. With Web Locks enabled, accept a stop, leave `finished` pending, advance through `STOP_SETTLE_MS`, and start the same process again. A persistent `busy` result confirms the regression; successful recovery refutes it. Compare this with the previous local-guard behavior. The public SDK reference describes stop completion but does not settle this promise-ordering question for `@uipath/robot` 1.3.3. ([docs.uipath.com](https://docs.uipath.com/robot/standalone/2023.4/developer-guide/sdk-specifications))
2. **[major]** web/src/lib/robot-launch.ts:108 — rule coderabbit: Question: Can an accepted cancel of a run that holds no job of its own stop another run's job that uses the same process name? Take run 7 with its job running for `Balady_License`. A later block for run 9 with the same process name reaches `launchStartedRun`. Robot JS answers "busy", and the platform accepts the cancel of run 9. This reaches `afterAcceptedCancel(9)` at web/src/lib/robot-launch.ts:111, then `endSessionOfCancelledRun(9)`. If that function stops by process name, it would also stop run 7's job. The new tests use different process names for the two runs (`sevenThenEight`). They never exercise this case. Check: Read `endSessionOfCancelledRun` and `stopJobOfCancelledRun` in web/src/lib/robot-session.ts. Confirm that they stop only a job recorded for the cancelled run's own id, as `followsJobOf` does. A probe would be a test with two runs on the same `process_name`. Run 7 follows its job. Run 9 gets "busy" and its cancel is accepted. The test asserts that `stopCurrentProcess` is not called.
3. **[major]** web/src/lib/robot-session.ts:208 — rule coderabbit: Question: Do `rememberLaunchedJob` and `forgetLaunchedJob` contain browser-storage exceptions? If storage access throws, `startRobotSession` can exit after assigning `current` but before installing its heartbeat timer (web/src/lib/robot-session.ts:204-213). Cleanup can also interrupt startup through `forgetLaunchedJob` (web/src/lib/robot-session.ts:162, web/src/lib/robot-session.ts:205). Check: Inspect both helpers in `web/src/lib/robot-previous-session.ts`. Confirm that denied storage access, malformed stored data, and failed writes cannot escape into session startup. A focused test should confirm that startup still installs its heartbeat when persistence fails.
4. **[minor]** web/src/components/robot/previous-session-notice.tsx:13 — rule coderabbit: **Add an explicit return type to `PreviousSessionNotice`.** The new function has no return annotation. Use `ReactElement | null`, or the repository’s equivalent component return type. As per coding guidelines: “Type hints on every function signature.”

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...6297e3e7e3ee on 2026-12-30 09:40._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot-launch.ts:65 — rule coderabbit: Question: Another tab can hold the job of run 7. In a second tab, does `launchRunFromCard(7)` pass the `followsJobOf(7)` guard, call `relaunchRobotRun(7)`, get "busy" from the process lock, and then cancel run 7 while the first tab's robot keeps working? (web/src/lib/robot-launch.ts:65-68, web/src/lib/robot-launch.ts:100-112) Check: Read `followsJobOf` in web/src/lib/robot-session.ts. Confirm whether it uses only this tab's state. If it does, open the card of run 7 in a second tab while the first tab's job runs. Click the run button. Watch for a new launch block and for `cancelRobotRun(7)`. Those two calls confirm the failure. A return of `ALREADY_RUNNING` with no request sent refutes it. The same-tab case is blocked at line 65. The new cross-tab lock can still produce the "busy" outcome that the comment at lines 57-61 describes. A possible fix is to check the localStorage record of `robot-previous-session.ts` (runId and processName) with `isProcessLockHeld` before `relaunchRobotRun`.
2. **[major]** web/src/lib/robot-session.ts:162 — rule coderabbit: Question: If browser storage is unavailable or a write fails, can `forgetLaunchedJob` or `rememberLaunchedJob` throw? During session startup, both calls can run after `current` is assigned but before the heartbeat timer and `pagehide` handler are installed (web/src/lib/robot-session.ts:200-214). An exception would leave the session partially initialized. During a job notification, an exception from `forgetLaunchedJob` would also interrupt the subscriber (web/src/lib/robot-session.ts:242-243). Check: Inspect both helpers in `web/src/lib/robot-previous-session.ts`. Confirm that storage failures cannot escape. A focused test with storage reads and writes that throw should confirm that startup still installs the heartbeat and that job notifications still complete. Also applies to: 208-208
3. **[minor]** docs/features/case-detail.md:159 — rule coderabbit: **Add the test names for the new hardening coverage.** The new entries name test files, but not individual tests. Include the test names that prove cross-tab exclusion, the previous-session notice, repeat-launch prevention, and bounded memory. As per coding guidelines, “Tests that prove it” must include “file and test names for the behavior, the roles and the scope.”

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
