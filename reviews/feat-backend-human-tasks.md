# Review: feat/backend-human-tasks

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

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

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...e793ad02b6c0 on 2026-12-08 14:03._

### Verdict
changes requested

### Findings

1. **[major]** app/services/nafath.py:`on_robot_step` — rule: tenancy/authz. Nafath task closure is not tied to the same run. On `success`, any open task for the Nafath step is closed as "done" (`task.state = "done"`), including one the owner opened for a different, earlier run or even a manually escalated/assigned task. Also, the closing path sets `done` without checking the task is still the Nafath owner's untouched task. Fix: record the `robot_run_id` on the Nafath task (e.g., in `check_result`) and close only a task created by that run.

2. **[major]** app/services/human_tasks.py:`complete_task` — rule: CLAUDE.md "authz". The `/tasks/{id}/complete` endpoint is guarded by `require("tasks","complete")` and then `_allowed()` re-checks the same permission, but `_task()` only requires `cases:read`. A user with `cases:read` and no `tasks:complete` gets a 403 from `require`, fine. However, `decide()` rejection path calls `hand_to_human(..., roles=REVIEW_ROLES)` and `record_agent_step` before `audit.record`, all in one transaction: if `hand_to_human` finds no licensing manager, `task.assignee_id` is set to None with state `escalated`, so the rejected approval is orphaned with nobody notified (`notify.assigned` queues nothing when assignee and escalation target are both None). Fix: when no licensing manager exists, refuse the rejection (409, Arabic message) or fall back to a global admin, so a rejected approval never has no owner.

3. **[major]** app/services/mailer.py:`_send_one` — rule: reliability/token handling. The email is sent first and the token hash is stored afterwards in the same commit. If the process dies between `send(...)` and `session.commit()`, the row stays `sending`, is re-claimed after 10 minutes, and a second email with a different token goes out. This is documented as at-least-once, but a link the first email carries can never be resolved (its hash was never stored). Fix: store `token_hash` and `token_expires_at` and commit before calling `send` (the token only becomes usable once the email is sent anyway), so any email delivered has a resolvable link.

4. **[minor]** app/services/mailer.py:`_send_one` — rule: tokens. A `failed` retry (status back to `queued`) after a send error generates a new token each attempt, which is fine, but the `TASK_CLOSED` branch writes status `failed` with a non-exception "error" and counts it the same as a send failure in operations. Fix: use a distinct terminal status or skip (e.g. `sent`-less `cancelled`) so failed-email alerting is not polluted.

5. **[minor]** api/tasks.py:`upload_document` — rule: DoS/resource limits. `file.file.read(MAX_BYTES + 1)` reads up to 10 MB into memory per request, which is bounded but happens before the permission/case checks in `documents.upload`. Any user with `documents:create` can force that read against any case id. Fix: acceptable at this size; consider checking `Content-Length` first or noting the bound.

6. **[minor]** app/services/sla.py:`apply_sla` — rule: engine determinism. Stage 3 sets `task.state = "escalated"` without reassigning the task to the licensing manager, so `my_tasks` still lists it under the original assignee and only the manager's `tasks:complete_escalated` path can close it, with no "my tasks" entry for them. Fix: either document that managers find it via the case view, or assign it as `hand_to_human` does.

7. **[nit]** app/services/email_render.py:`render` — the link in the "تم التنفيذ" button appends `&action=complete`, which assumes the link already has a query string; fine today, but fragile if `web_base_url` is changed. Fix: build the URL with `urllib.parse`.

### Notes
- The migration, outbox pattern, `uq_tasks_open_step` handling, STARTTLS verification, and openapi regeneration look consistent with the checklist.
- New files all appear to be under the 300-line limit; `tests/test_task_emails.py` (287) is within the 500 limit.
- I did not run the tests or open the working tree; findings are based on the diff only.
- Finding 2's first sentence is background; the actual problem is the orphaned rejected approval.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...ac339e2f9f9b on 2026-12-08 14:11._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/email_render.py:29 (`_env = Environment(autoescape=True…)`, used by `_TEXT`) — rule security/correctness (email rendering): the plain-text template shares the autoescaping environment. In the text part, `done_url` renders as `...?token=X&amp;action=complete`, so the `action=complete` parameter is lost for anyone using the text alternative. Branch names, notes and reasons with `&` or `<` are also HTML-escaped in plain text. The tests only split on `token=`, so they miss it. Fix: use a second `Environment(autoescape=False)` for `_TEXT`, and assert the exact `done_url` in the text body in a test.
2. **[minor]** app/services/sla.py:46 (`apply_sla`) and app/services/engine.py `_apply_sla` — rule idempotency/concurrency: `sla_stage` is updated by a plain read-then-write. Two overlapping `step_case` attempts (the same retry case that motivated `uq_tasks_open_step`) can both see stage 0 and both queue the reminder, overdue or escalation emails. `notifications` has no uniqueness on (task, kind, stage). Fix: advance the stage with a conditional `UPDATE tasks SET sla_stage=:new WHERE id=:id AND sla_stage<:new` and act only if `rowcount == 1`.
3. **[minor]** api/tasks.py:92 — rule API robustness: `int(request.headers.get("content-length") or 0)` raises `ValueError`, and so returns a 500, on a malformed header. Chunked uploads with no header skip the early 413 and are only bounded later. Fix: wrap the parse in a try/except and return 400 or 413. State in the docstring that Starlette already spools the multipart body before the handler runs.
4. **[minor]** app/services/engine.py:97 (`start_task`) — rule DESIGN §5 (the person must learn of the task): a person step with no holder of its role stays `assigned` with `assignee_id=None`, and `notify.assigned` queues nothing for it. Only `escalated` tasks fall back to the licensing manager. Nobody is emailed, and the SLA reminders also go to nobody (`queue` skips `None`). Fix: for an unassigned person task, send `escalated` to `escalation_target`, or open it as `escalated` as `nafath._open` does.
5. **[nit]** app/services/documents.py:68 — the S3 `put` happens before `session.commit()`. If the commit fails, an orphan object stays in storage. Acceptable, but a comment would help.
6. **[nit]** app/services/notify.py (end of file) — trailing blank line after `assigned()`.

### Notes
- Checked and found correct: the token is stored as SHA-256 only, committed before the SMTP call, bound to the recipient, single-use and expiring. The claim/`UNCONFIRMED` logic, the new `approvals:decide` and `documents:create` policy entries, tenant filters on the user-facing paths, the migration's `downgrade`, and `openapi.json` all look right.
- `mailer.send_pending` queries `Notification` across tenants. That is fine for the worker, but keep it that way and don't expose it through the API.
- The Nafath success handler closes the task directly, without the assignee check. This is intentional (the platform closes it), but it is worth a line in the Codex round.
