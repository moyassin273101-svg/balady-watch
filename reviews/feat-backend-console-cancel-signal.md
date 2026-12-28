# Review: feat/backend-console-cancel-signal

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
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
