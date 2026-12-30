# Review: fix/web-robot-launch-hardening-2

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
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
