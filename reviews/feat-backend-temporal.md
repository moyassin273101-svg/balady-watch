# Review: feat/backend-temporal

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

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
