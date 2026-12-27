# Review: feat/web-robot-console

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.) - origin/main...47e075867f96 on 2026-12-27 08:38._

### Verdict
`changes requested`

### Findings

1. **[major]** `web/src/components/robot-console/robot-console-view.tsx:41` — rule 1.1 / 10.2: «إعادة الفحص» is rendered only when `state.robot` is `missing` or `failed`, yet `RobotConsole.skip()` (`web/src/lib/robot-console.ts:189`) also skips runs for `processMissing` and `notAllowed`, when Robot JS itself is fine (`robot === "ok"`). `skipped` is cleared only by a successful `checkRobot()` (load or recheck), so in the ordinary "process not published yet" setup the operator has no control to clear it: after the server releases the run on start timeout, the stream resends it and `enqueue` (`robot-console.ts:142`) silently drops it until the page is reloaded/re-entered. The handoff says this holds only "until «إعادة الفحص»" (`docs/features/robot-console.md:92-94`), which is not available in that state. Fix: show the recheck control whenever `notInstalled.length > 0` or any run was skipped (e.g., in `AllowedProcesses` or the error area), or update the handoff and retry automatically; add a test for the `processMissing` → recheck → retake path.

2. **[minor]** `web/src/lib/robot-console.ts:134` — rule 1.1: every `reconnecting` status clears and re-arms the 5 s `offlineTimer`, and the stream emits `reconnecting` at the start of every failed retry attempt (1 s, 2 s, 4 s apart). While the network/server stays down, «غير متصل» therefore appears after ~12 s (up to ~30 s later in the backoff) instead of the 5 s in `docs/features/robot-console.md:105`; the existing test only fires one `reconnecting`. Fix: start the timer only when `offlineTimer === null` (clear it on `live`, `connecting`, `failed`, `stop()`) and test repeated `reconnecting`.

3. **[minor]** `web/src/lib/robot-console.ts:105` — rule 10.2 / 1.2: `load()` stores only `config.message` in `configError`, dropping `ApiResult.status`, and `RobotConsoleView` (`robot-console-view.tsx:31`) passes `ErrorState` an error without `status`. A 403 therefore never shows the shared `NoPermissionState` that `docs/features/robot-console.md:103` promises; it shows the generic error with a retry that will fail again. Fix: carry `configStatus` in the snapshot and pass `error={{ message, status }}`, or correct the handoff.

4. **[minor]** `web/src/lib/robot-console.ts:64` — rule 1.1: `stop()`/`restart()` bumps `cycle` but does not release `taking`, and the in-flight `reserve` fetch is not aborted. If that promise does not settle (a hanging fetch), `pump()` keeps returning on `taking !== null` after a restart, so the console silently reserves nothing (with runs shown as waiting) and no error. Note a plain `this.taking = null` in `stop()` would let the old `finally` (`robot-console.ts:160-163`) clobber a newer take, so guard it: check `this.taking === next.runId` (or `cycle`) in `finally`, and/or pass an `AbortSignal` to the request.

5. **[minor]** `web/src/lib/datetime.ts:138` — rule 8.1: the new `riyadhTime` (device-time-zone independent "HH:MM:SS") has no test in `datetime.test.ts`; the documented "job is remembered when the user moves to another page and back" (`use-robot-console.ts` module singleton + `stop()`/`start()` keeping `current`) is also untested — `robot-console.test.ts` only checks "reserves nothing after stop()". Fix: add a test with a pinned `Date` and a flipped device TZ, and a `stop()` → `start()` test proving a running job is kept and no second reserve happens.

### Notes
- The PR body (MCP verification, Security review extra layer) is not in the diff; confirm those sections exist before the round (checklists 9 and 10.3).
- Leaving the console route while a job runs calls `stop()` → `stopBeats()`, so the backend marks the device offline and raises a critical alert after 3 heartbeat intervals even though UiPath is running (the job is kept on return). Worth confirming that is intended given the handoff mentions moving to another page and back.
- On desktop, «كونسول الروبوت» sits under «المزيد»; for the `robot_console` user it is their only link, so the bar shows just «المزيد» (mobile shows it in the menu).
- The generated contract already has the console schemas (`zConsoleConfig`, `zConsoleReservation`, `zGetConfigRpaConsoleConfigGetResponse`, `zHeartbeatRpaConsoleHeartbeatPostBody`, …), so the new `api-contract.ts` entries resolve.
- The `event-stream.ts` extraction looks behaviour-preserving for `case-stream.ts`; `robot-js.ts` keeps the token out of returned values and errors.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.) - origin/main...fb68ace106b7 on 2026-12-27 08:46._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `web/src/lib/robot-console.ts:192` — rule 1.1: `take()` sets `current` and registers `jobEnded` without checking that the take still owns the live job. If the page is left and re-entered (or «إعادة الاتصال» is pressed via `restart()`) while `reserve` or `robot.start` is in flight, the old take's start resolves into the new cycle: it overwrites `current` (clobbering a job the new cycle already started) and its `jobEnded` (`:222-233`) later clears `current` and calls `pump()`, so the console reports the wrong running process and can reserve/start another run while the newer one still runs. Fix: after `robot.start`, only `set({ current: run })` when there is no `current` (or tag the job and keep the older one out of `current`); in `jobEnded`, clear `current` only when `this.snapshot.current?.runId === run.runId`; add a test where a stopped cycle's `robot.start` settles after a restart.

2. **[minor]** `web/src/lib/robot-js.ts:51` (and `web/src/lib/robot-console.ts:121`) — rule 1.1: `checkRobotJs`/`startWithRobotJs` race the SDK call only against the `missing-components` event; neither has a timeout, and `checkRobot` puts the page in `robot: "checking"` for the duration. If the SDK call never settles (e.g. the local robot waits on the consent prompt, the case `docs/features/robot-console.md:130` says was never tried), the page stays on «جارٍ فحص الاتصال…» forever: «إعادة الفحص» is only rendered when `robot` is `ok` (AllowedProcesses) or `missing`/`failed` (SetupSteps), so there is no control and queued ready runs never start. Fix: add a timeout in `withMissingComponents`/`checkRobot` (map to `"failed"`), and/or render the recheck control while `robot === "checking"`.

3. **[minor]** `web/src/components/layout/app-header.tsx:34` — rule 8.1: the new visibility rule ("when every allowed link sits under «المزيد», show them in the bar") is new user-visible behaviour with no test, and it lives in a 2-line branch inside the component, unlike the rest of the navigation rules. Fix: move it into `nav.ts` (e.g. `splitNavItems(items): { bar, more }`) and add a `nav.test.ts` case for `["rpa_console:listen"]` (bar has `/robot-console`, `more` empty) and for `[]`.

4. **[nit]** `web/src/lib/robot-console.ts:88` — rule 1.2: `AllowedProcesses` (`web/src/components/robot-console/console-status.tsx:128`) renders «إعادة الفحص» whenever `robot === "ok"`, but `recheck()` returns silently while a run is being reserved or started (`taking !== null`): the click does nothing and says nothing. Fix: expose the "taking" state so the button is disabled/hidden (or let the recheck run once the take ends).

5. **[nit]** `web/src/lib/robot-console.ts:70` — rule 1.1: `timers` never drops a timeout that has fired, and `attempts` keeps an entry for a run whose transient reserve failure was followed by success or by 409/404 (`reserveFailed` only deletes on the final failure, `:214`). On a robot PC left open for days both grow with every failed reserve. Fix: remove the timer from `timers` when its callback runs (the `cycle` check already guards it) and delete the `attempts` entry in the `take` success path and before the 409/404 return.

### Notes
- Round 1's findings all appear addressed: recheck available whenever Robot JS answers, offline timer armed once per outage, `configError.status` passed to `ErrorState` (403 → `NoPermissionState`), `taking` released in `stop()`, `riyadhTime` and the stop/start "job kept on return" tests added.
- The PR body is not in the diff: confirm the "MCP verification" and "Security review (Claude, extra layer)" sections exist and that the feature file is linked (checklists 9.1, 10.3).
- A `failed` start keeps `robot: "ok"` and the heartbeat running while the run is skipped; that matches the handoff's "Start failures" paragraph but sits beside the "no heartbeat while Robot JS does not reach the robot" line — worth confirming which is intended.
- Reserve retries a 429 after the fixed 5 s and drops `ApiError.retryAfter`; it matches the handoff text, just noting it will usually be refused again until the window passes.
- `docs/features/robot-console.md` says the role is «جهاز الروبوت» while `web/src/i18n/ar.json` labels `robot_console` as «كونسول الروبوت»; harmless, but one name would read better.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...0466a4e246bd on 2026-12-27 09:11._

### Verdict
`approve with nits`

### Findings

1. **[minor]** `web/src/lib/robot-console.ts:216` — rule 1.1 / 10.2: after a start times out (`take`, lines 199-211 → `noAnswer`), the late answer is handed to `adopt`, which returns silently when `current` is already set. If the operator pressed «إعادة الفحص» and a queued run was started in the meantime (`pump`, lines 173-187), the late-started UiPath job is never tracked: it is not shown as running, never enters history, its end never frees the device, and the console can start another run while it still runs — two processes on the PC, and `docs/features/robot-console.md:98-99` ("A start that answers later is still shown as the running process") is not true in that order. Fix: keep `pump()` blocked while a timed-out start promise is still pending (or remember the late job and start nothing new until it ends), or state this limit in the handoff.

2. **[minor]** `web/src/lib/robot-console.ts:126-143` (and `docs/features/robot-console.md:104-107`) — rule 10.2 / 1.2: the console sends no heartbeat until `checkRobot` returns ok. On a robot PC whose Robot JS check fails (`missing` / `failed` / `noAnswer`), the page calls only `GET /config` and `GET /stream`, and neither calls `svc.console_of` (`api/rpa_console.py:42-74`); no `robot_consoles` row is ever made, so `sweep()` has nothing to mark `offline` and the `offline:<console>:<time>` alert is never raised. The handoff's stated purpose ("No heartbeat and no reserve while Robot JS does not reach the robot, so the platform's offline alert tells people the device cannot work") therefore holds only for a device that has heartbeated before. Fix: send one idle heartbeat when the config loads, before/independently of the Robot JS check, so the row exists and stopping the beats then produces the offline alert; or correct the handoff and record the backend follow-up.

3. **[nit]** `web/src/components/robot-console/console-status.tsx:77` — rule 1.2: while `robot === "checking"` (the first 20 s on load and on every «إعادة الفحص») the idle card says «لا توجد عملية جارية، ولن تبدأ أي عملية حتى يتصل Robot JS بروبوت UiPath» (`robotConsole.process.paused`), although the check has not failed. Fix: show the neutral `process.idle` sentence for `checking` as well, or add a "checking" variant.

4. **[nit]** `docs/features/robot-console.md:125-128` — rule 10.1: the Tests list names `robot-console.test.ts`, `robot-console-api.test.ts`, `robot-js.test.ts` and `nav.test.ts`, but not the new `robot-console-inflight.test.ts` (or `robot-console.fixture.ts`), which is where the "one run in flight" and "Robot JS does not answer" behaviour described just above is actually tested. Fix: add both files to the list.

### Notes
- Round 2's two minors are fixed (late job no longer clobbers `current`; checks and starts now time out, «إعادة الفحص» available whenever Robot JS answers). Round 2's nits are still open: the flat-nav rule sits in `app-header.tsx:34-36` with no `nav.test.ts` case; `recheck()` still returns silently while `taking !== null`; `timers`/`attempts` are still not pruned when a timer fires or on a successful / 409 / 404 reserve.
- A reserve that succeeds after the page was left (`robot-console.ts:194`) or after the 30 s timeout leaves the run reserved on the server, so it is released at the start timeout with a critical `START_LOST` alert and audit row. The handoff says "nothing is started" but not that an alert follows; one line in "Web limits" would help.
- PR body is not in the diff: confirm the "MCP verification" and "Security review (Claude, extra layer)" sections and the link to `docs/features/robot-console.md` (checklists 9.1, 10.3).
- Checked and clean: `event-stream.ts` stays behaviour-preserving for `case-stream.ts`; `robot-js.ts` keeps the launch block and job output/error out of returned values; `logContractMismatch` logs only route and field paths, so a reserve contract mismatch cannot leak the callback token; `new Date()` + `EPOCH.setTime(0)` in the fixture sidesteps `datetime-guard.test.ts` and the `no-restricted-syntax` Date rule; file sizes (289-line `robot-console.ts`, 308-line test) and the Arabic copy are within the rules.
