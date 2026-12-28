# Review: feat/backend-cancel-running-run

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...d646e55cd6d4 on 2026-12-28 15:26._

### Verdict
changes requested

### Findings
1. **[major]** docs/API_CONTRACT_P2.md:396 — rule coderabbit: Question: After a launched `submit_renewal` becomes `cancelled`, does the next request select `check_status`? Cancellation now creates this state through app/services/robots.py:301-303. If the guard excludes cancelled runs from its history, it can permit another submission with an unknown prior outcome. Check: Inspect the history query and action selection in `app/services/robot_guards.py`. Trace a submission through launch, cancellation, and another request through both operator and agent entrypoints. Both must select `check_status`. The listed test is not supplied, so its assertions cannot settle this check.
2. **[major]** docs/features/robot-console.md:75 — rule coderabbit: Question: Do the step, file, and result handlers reject a cancelled run before writing any callback effects? Cancellation retains token hashes through `finish_run()` (app/services/robots.py:303, app/services/robots.py:338-348). The callback implementations are not supplied. Locking the row alone does not establish that each handler rejects `cancelled`. Check: Inspect the shared callback lookup and each handler’s terminal-state check. With a valid token from a running run, cancel the run and send a step, file, and result callback. Confirm 409, unchanged run state, and no new step, document, stored upload, or result effects.
3. **[major]** app/services/robots.py:301 — rule coderabbit: **Keep the account reserved until the cancelled process stops.** Accepting `running` here lets another run use the account while the cancelled process continues portal work. The handoff explicitly states that the console does not consume `stop_run` yet. Preserve account ownership until termination is confirmed. Block both queue promotion and fresh acquisition during that interval. <details> <summary>Step by step</summary> 1. Run A is executing portal work. Run B is queued for the same account. 2. **Cancellation marks A `cancelled` before its process stops.** `finish_run()` releases its status-based account ownership and promotes B. (app/services/robots.py:303-304, app/services/robots.py:338-355) 3. B becomes `ready` and can be launched. Account acquisition counts only runs in `LOCK_STATUSES`. (app/services/robots.py:166-177, app/services/robots.py:359-365) 4. A can continue running because the console ignores `stop_run`. The handoff explicitly describes this overlap. (docs/features/robot-console.md:60-62, docs/features/robot-console.md:80-81) **Expected:** Only one process uses the portal account until the first process stops. **From code:** Cancelling A permits B to start before A
4. **[major]** openapi.json:15725 — rule coderabbit: Question: If a result callback authenticates while the run is `running`, can it commit after cancellation and overwrite `cancelled` or advance the task? The new contract permits this cancellation. The supplied tests send callbacks only after cancellation completes (tests/test_robot_cancel_running.py:99-109). Check: Inspect `callback_run`, `cancel`, and `robot_results.record_result` for transaction locking or an atomic status check. Pause a result callback after authentication, commit cancellation in another session, then resume the callback. The run must remain `cancelled`, and the callback must not advance the task.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
