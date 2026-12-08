# Review: feat/backend-human-tasks

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...76db8806a38e on 2026-12-08 13:51._

### Verdict
changes requested

### Findings
1. **[major]** app/services/agent_checks.py:~164 (`fail_check`) with app/services/sla.py:~45 — rule SLA/engine: a task returned to a person (`rejected`) keeps its old `assigned_at`, `due_at` and `sla_stage`. `fail_check` does not reset them, unlike `hand_to_human`. If the agent returns the work after the SLA has mostly or fully elapsed, `apply_sla` acts on the next `step_case`. The person gets a "returned" email and then an immediate "escalated" or "overdue" email, with no time to fix anything. Fix: when returning a task to a person, restart the clock (`assigned_at = now`, `due_at = now + sla`, `sla_stage = 0`). Add a test for a late return.

2. **[major]** app/services/mailer.py:~47 — security (secrets/transport): `smtp.starttls()` is called without an SSL context. Python's default for `starttls()` does not verify the server certificate or hostname. `SMTP_USER` and `SMTP_PASSWORD` are then sent over a connection open to MITM. Fix: `smtp.starttls(context=ssl.create_default_context())`.

3. **[minor]** app/services/mailer.py:~58 (`send_pending`/`_send_one`) — correctness/idempotency: queued rows are read without a claim or lock, and each is committed only after the SMTP send. Two worker processes, or a crash between send and commit, send the same email twice. The docs and `worker.py` say a second worker is harmless, which is no longer true now that `mail.run` sits in the same process. Fix: claim the row first (an atomic `UPDATE … SET status='sending' WHERE status='queued'`, or `FOR UPDATE SKIP LOCKED` on Postgres), or document that exactly one worker must run.

4. **[minor]** app/services/nafath.py:~58 (`on_robot_step`/`_open`) — concurrency/consistency: `_open` inserts a task for a step with no `IntegrityError` handling. The engine handles that conflict on `uq_tasks_open_step`, so a race between a robot callback and `step_case` returns a 500 to the robot callback. Also, if the Nafath task is already `done`, a later `login_nafath_requested` from a re-run opens a second task for the same step, because only open states are checked. The robot's `success` closes the task with no `audit_log` row. Fix: use a savepoint and catch the integrity error. Decide explicitly whether a second Nafath task is wanted, and audit the system close.

5. **[minor]** app/services/documents.py:~55 — input validation: `kind` is free text (≤32 chars) from the client. Other code may use `Document.kind` to pick evidence or robot output (for example `downloaded_license`), so an uploader can pose as a robot document. Fix: allowlist the kinds a person may upload (for example `evidence` and a few named ones), or prefix them.

6. **[nit]** app/services/human_tasks.py:~100 (`decide`) — a rejected approval that was escalated by the SLA (still `escalated`, not a hand-off) can be rejected again by the manager. This creates another hand-off and agent step, and nothing stops repeated rejects. Consider refusing `decide` on a task that is already a hand-off (`is_handoff`).

### Notes
- Tests are broad (SLA stages, hashed tokens, retry, Nafath, authorization). Missing: the late-return case (finding 1) and a unit test of the SMTP STARTTLS and login path.
- Checked as OK: migration 0013 matches the model and has a working downgrade. `robots.py` shrank. `_evidence` was renamed to `check_evidence` and has no other callers. New files stay under 300 lines.
- `AGENTS.md` correctly lists this branch for a Codex round after 2026-12-22. The task-link token is hashed, bound to the recipient, used once and expires. `openapi.json` is consistent with the new endpoints.
