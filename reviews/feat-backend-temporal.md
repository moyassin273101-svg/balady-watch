# Review: feat/backend-temporal

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...7f270656edaa on 2026-12-08 11:12._

### Verdict
`changes requested`

### Findings
1. **[major]** workflows/relay.py:~48-75 (`signal`, `poll_once`, `start`) — rule reliability / outbox relay: `poll_once` advances `self.cursor` before any case is signaled, and `signal` only catches `RPCError`. `start_workflow` with `ALLOW_DUPLICATE_FAILED_ONLY` raises `WorkflowAlreadyStartedError` when a workflow for an active case has already completed. That error is not an `RPCError`. It escapes mid-loop, so the remaining cases in that batch lose their wake-up for up to `ENGINE_POLL_SECONDS` (1 h). In `start()` the same exception, or a Temporal outage, is not caught and kills the worker at boot. Fix: catch `WorkflowAlreadyStartedError` and other per-case errors inside `signal`, log them and continue. Advance the cursor only after the batch is handled, or make the whole poll retry from the old cursor. Wrap `start()` in the same retry handling as `run`. Add a test with a fake client that raises on one case.

2. **[major]** workflows/relay.py + app/services/case_feed.py:~27 — outbox ordering: the relay reads `CaseEvent.id > cursor`. Your own decision for the SSE stream notes that two writers can commit out of id order, and the stream compensates with a look-back window. The relay has no equivalent. If event 11 commits before event 10, the cursor passes 10 and that signal is never sent. Fix: apply the same look-back (re-read the newest ids from the last N seconds and de-duplicate), or tolerate gaps. Signals are idempotent, so re-signaling is cheap.

3. **[major]** workflows/case.py:~45-48 and workflows/activities.py:~40 — workflow loop: `agent_check` returns `None` when the task no longer waits for a check or another check holds the claim. `_check` ignores that value and returns True, so the loop does `continue` straight back to `step_case`. If `step_case` still answers "check" (a race, or `checkable_task` not accounting for `check_claimed_at`), this becomes a hot loop of activities. That path also skips the `_too_long()` continue-as-new check, so the history grows without bound. Fix: have `_check` return False on `None`, so the workflow waits. Also run the `_too_long()` check on the `continue` path. Add a Temporal test for a `None` result.

4. **[minor]** workflows/worker.py:~33 (`activity_slots`) — on SQLite the worker runs one activity at a time, and `agent_check` can run up to 15 minutes. One LLM check therefore blocks `step_case` for every other case. Fix: use a separate task queue or worker for `agent_check`, or at least document that the SQLite worker is only for demos.

5. **[minor]** app/services/engine.py:~172 (`step_case`) — `datetime.utcnow()` is deprecated and returns a naive datetime. Fix: confirm this matches the convention of the other services; if not, use a single shared "now" helper.

6. **[nit]** workflows/relay.py:~46 — `set_workflow_id` runs a DB `UPDATE` and commit after every signal-with-start, although it only matters the first time. Fix: skip it when the workflow id is already known.

### Notes
- I did not open `docs/REVIEW_CHECKLIST.md` or the rest of the repo; the findings come from the diff only. The `checkable_task` behavior on the claim in finding 3 is inferred and should be verified.
- The tenant, idempotency and Arabic-message rules look respected. File and function sizes are within limits.
- `tests/test_engine_temporal.py` imports `Asset` inside a function; move it to the top.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...be440bd0b910 on 2026-12-08 11:18._

### Verdict
`approve with nits`

### Findings
1. **[minor]** workflows/relay.py:100 — rule: reliability / no lost signals. `poll_once` moves the cursor only after every case has been signalled. A non-RPC error from one case (for example the DB error in `set_workflow_id`, which runs inside `_start`) makes `run()` log the error and retry the same batch forever. That one poisoned case blocks the signals for every other case in the batch. `signal()` only swallows `WorkflowAlreadyStartedError` and non-transient `RPCError`. Fix: catch and log per-case errors in `poll_once`, and re-raise only the transient Temporal errors that should hold the cursor. Alternatively, treat a failure of `set_workflow_id` as non-fatal, because the signal has already been delivered.

2. **[minor]** cli.py:157-169 — rule: CLI error handling. `Client.connect` raises `RuntimeError("Failed client connect …")`, not `OSError`, when Temporal is down. The Arabic "can't reach Temporal" message will therefore rarely fire, and the user gets a traceback. Fix: catch `RuntimeError` (or wrap the `connect()` call in `workflows/worker.py` and raise a dedicated error).

3. **[minor]** workflows/worker.py:34-37 — With Postgres, `max_concurrent_activities=8`, and an `agent_check` can hold a slot for up to 15 minutes. Eight concurrent checks would block every case's `step_case` activity, which includes closing cases and creating new tasks. Fix: use separate task queues or workers for `agent_check` and `step_case`, or at least cap the checks (for example a second worker with `max_concurrent_activities` for `agent_check` only).

4. **[nit]** app/services/case_feed.py:55 — rule: tenancy. The `Case` lookup filters only on `Case.id.in_(...)`, not on `tenant_id`. The result is keyed by `(tenant_id, id)` and the module docstring explains it is a system read for the worker, so it is correct. A `(tenant_id, id)` tuple filter would make the rule checkable at a glance.

5. **[nit]** workflows/relay.py:40 — `self.known` grows with every workflow id for the life of the process. Cap it or clear it for closed cases.

6. **[nit]** scripts/infra.ps1:119 — This still prints `localhost:7233`, while `.env.example` and the code now use `127.0.0.1` (rule: Local URLs use 127.0.0.1). It is only a help string, but it is inconsistent.

### Notes
- `cli.py` is 279 lines after the change, under the 300 limit. `engine.py` and `relay.py` are within the size limits.
- Each `step_case` call emits events (`touch`, `set_case_state`) that the relay turns back into a signal. This costs at most one extra idempotent `step_case` per transition, which is acceptable. The reset of `_changed` before each step and the wait on `poll_seconds` after a check that did not run both handle the self-wake correctly.
- No API surface changed, so `openapi.json` is correctly untouched. The docs (`DESIGN`, `DECISIONS`, `API_CONTRACT`, `CLAUDE.md`) are updated consistently.
- I could not run the integration tests (no shell in this session). `result_type=str | None` and the `start_local` download in CI rest on the SDK behaving as the tests assume.
