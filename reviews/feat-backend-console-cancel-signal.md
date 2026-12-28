# Review: feat/backend-console-cancel-signal

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...5ca9413719b3 on 2026-12-28 12:14._

### Verdict
changes requested

### Findings
1. **[major]** docs/features/robot-console.md:59 — rule coderabbit: Question: When a device reports a cancelled run, does the shipped console consume `stop_run=True` and stop that run's UiPath process? The API now returns the flag at api/rpa_console.py:130-131. The supplied changes do not show the heartbeat consumer or the Robot JS stop operation. If the consumer ignores the new field, the documented stop behavior does not occur. Check: Inspect the response handling in `web/src/lib/robot-console-api.ts`, `web/src/lib/robot-console.ts`, and `web/src/lib/robot-js.ts`. Confirm that response parsing preserves the flag, that the consumer stops the reported run's job, and that the console waits for that job to end before reserving another run. A focused frontend test with a running job and a `stop_run=True` heartbeat response would settle this concern.
2. **[minor]** app/services/robot_console.py:190 — rule coderabbit: **Preserve the heartbeat timestamp for successful runs too.** For a `done` run, `stop` is false. This branch therefore updates `last_heartbeat_at` after completion. This contradicts the new contract in docs/features/robot-console.md:64, which says that heartbeats no longer change a finished run's timestamp. Update the timestamp only for live statuses. Keep `stop_run=False` for `done`. Add a test that finishes a run, sends a later heartbeat, and checks that the timestamp stays unchanged.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...3b77477d8fd6 on 2026-12-28 12:21._

### Verdict
changes requested

### Findings
1. **[major]** app/services/robot_console.py:194 — rule coderabbit: Question: Do existing direct callers still access `.state` or `.last_seen_at` on the heartbeat result? Line 194 now returns `Beat`, not `RobotConsole`. Such callers would raise `AttributeError`, including on an idle heartbeat. The supplied API caller uses the new wrapper correctly. Check: Inspect all calls to `robot_console.heartbeat`, including `tests/test_robot_console.py`, at the reviewed revision. Confirm that callers which read console fields use `.console`. Run the existing console tests as well as the new stop-signal tests.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...8b7ae600b77b on 2026-12-28 12:41._

### Verdict
changes requested

### Findings
1. **[major]** web/src/types/api.d.ts:2788 — rule coderabbit: Question: Do existing typed heartbeat fixtures return `{state, last_seen_at}` without `stop_run`? Line 2788 now makes `stop_run` required. Such fixtures would fail TypeScript checking even though the shipped console does not yet use the flag. The handoff identifies mock heartbeat tests at docs/features/robot-console.md:158-163. Check: Inspect the heartbeat response constructors and return types in `robot-console.fixture.ts`, `robot-console.test.ts`, and `robot-console-api.test.ts`. Run the repository's TypeScript check. Existing typed responses without `stop_run` confirm the concern; updated responses or independent mock types refute it.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

**Extra round (owner decision 2026-12-28):** round 4 of feat/backend-console-cancel-signal, reviewer opencode - the three AI rounds are used and the owner approval round found no new code to approve since round 3; the round-3 major is a question refuted by evidence (web tsc and 943 vitest tests pass with the regenerated types); the owner authorized this one round, no fifth round.

## Round 4

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...0f467a5f825d on 2026-12-28 13:25._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/robot_console.py:41 — rule 8.1: `STOP_STATUSES` adds `"expired"` and `docs/features/robot-console.md:58` documents it as a stop reason, but no test exercises it; the new tests cover `cancelled`, `failed`, `done`, `running`, `ready` and idle only, so a regression on that branch (e.g. someone narrowing `STOP_STATUSES`) would pass the suite. Fix: add a test that reserves a run whose `ready_at` is already older than `RPA_START_TIMEOUT_MINUTES` (reserved recently, so `robot_console.sweep` has not released it) and beats after the start timeout: assert the sweep sets `expired`, `stop_run is True` and `last_heartbeat_at` stays at the launch time.
2. **[nit]** tests/test_robot_console_stop.py:56 — `assert idle.json() == {**idle.json(), "stop_run": False, "state": "idle"}` compares the body with itself, which hides what is being checked and skips a status check on the idle beat. Fix: `assert idle.status_code == 200`; `body = idle.json()`; `assert (body["state"], body["stop_run"]) == ("idle", False)`.
3. **[nit]** tests/test_robot_console_stop.py:24 — the `# noqa: F401 - fixtures` comment covers `principal`, which is the helper function from `tests/test_robots.py`, not a fixture. Fix: move it to its own import line or reword the comment, so a later cleanup does not remove it as an unused fixture.

### Notes
- Round 3's "major" (web fixtures typed without `stop_run`) is refuted by the code: `sendConsoleHeartbeat` returns `"ok" | "notOwned" | "error"` (`web/src/lib/robot-console-api.ts:43-53`), `robot-console-state.ts` types `heartbeat` as that string union, and no web file names `ConsoleState`; `api.d.ts`/`zod.gen.ts` match `openapi.json` and `web/src/schemas/generated.test.ts` guards the Zod file against hand edits.
- The stop signal does not reach a device whose reservation the start timeout released (`robot_console.sweep` → `_release` clears `console_id`, so the next beat is 404). A UiPath process that started after the 120 s release and never called back cannot then be told to stop, and its callback token is already void. This is disclosed at `docs/features/robot-console.md:66`; worth a follow-up, not a defect of this diff.
- `expired` → `stop_run: true` is reachable only when a console reserves a run that is already close to `RPA_START_TIMEOUT_MINUTES` (default 10 min) and it expires while still held; otherwise a held `ready` run is released first at `RPA_CONSOLE_START_SECONDS` (120 s). That matches the handoff wording, but frontend wiring should not assume expired runs are signalled.
- The handoff correctly says the web console does not read `stop_run` yet (verified: `web/src/lib/robot-console.ts:286-298` and `robot-console-api.ts` ignore the body); since the backend session cannot edit that logic, make sure the request to the frontend session is in the PR's "Requests to other owners".
- PR-body items (MCP verification section, Security review section, handoff link) were not checkable from the attached diff.
