# Review: feat/web-robot-console

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to opencode/deepseek-v4.1-flash-free:** coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.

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
