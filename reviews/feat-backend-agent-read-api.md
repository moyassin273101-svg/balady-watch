# Review: feat/backend-agent-read-api

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: gemini (gemini/gemini-3.8-flash); round 3: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: no answer within 900 s

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...9b8d93d03d8d on 2026-12-08 00:48._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/stream.py:`read_events` / app/services/events.py:`emit` — rule 1.1 (edge cases): the outbox cursor is `case_events.id`, and `last_id` jumps to the highest id read. On Postgres, ids are allocated at INSERT but become visible at COMMIT. Two writers on the same case, for example a robot callback and a sweep or the seed, can commit out of order. The event with the lower id then commits after the reader has passed it, and a client resuming with `Last-Event-ID` never gets it. Fix: say in the contract and `docs/DECISIONS.md` that clients must re-fetch the REST state on reconnect, or read with a small overlap window (resend ids after `last_id - N`, which is safe because the events are idempotent upserts). Alternatively, take a per-case advisory lock in `emit`.

2. **[minor]** api/stream.py:`_seconds` — rule 1.2 (errors not swallowed): `float(os.getenv(...))` on a malformed `SSE_*` value raises `ValueError` after the DB read and returns a bare 500 on every stream request. Fix: validate or clamp the values, falling back to the defaults, and log a warning.

3. **[minor]** app/services/seed.py:`_seed_case_progress` — rule 1.1: `first = case.tasks[0]` assumes the relationship is ordered. If `Case.tasks` has no `order_by`, the "first step" task is arbitrary on Postgres, and the seed would mark the wrong task done. Fix: pick the task whose step has the lowest `seq`, or give the relationship `order_by=Task.id`.

4. **[nit]** tests/test_file_size_hook.py:16 — rule 2.5 (tests): `"scripts\review_gate.py"` is a non-raw string, so `\r` is a carriage return. The case passes, but it does not test the backslash-path normalisation it was written for. Fix: use `r"scripts\review_gate.py"`.

5. **[nit]** app/services/robots.py:`run_mock` — rule 1.2: `_token_run` can return `None`, and the next line dereferences `run.action`. Before this change `session.get` had the same weakness, but this diff touched the line. Fix: return early with a log line when `run is None`.

6. **[nit]** app/services/robot_views.py:`diagnostics` — rule 2.5 (60-line function limit): the function is moved code that this diff also edited, and it is about 60 lines, right at the limit. Fix: pull the per-account and per-robot loops into small helpers (`_account_row`, `_robot_row`). This is cheap now that the code sits in a new file.

### Notes
- Each open stream does one threadpool DB read per second (`SSE_POLL_SECONDS`). That is fine for the demo, but P2.4 should replace the polling with LISTEN/NOTIFY or a broadcaster before many panels stay open.
- The role-revocation-during-stream limit is documented in `docs/DECISIONS.md`. That is acceptable because the stream's lifetime is capped at the token's expiry.
- Nothing emits a `case` event when a case's state changes after it is opened (closing, cancelling, `waiting_human`), so the "stream ends when the case closes" behaviour is only exercised in tests until P2.4/P2.5 add those writers. The API contract says so.
- The tenant filters added to the robot queries (`_acquire`, `_promote_next`, `queue_position`, `record_step`) are a real isolation fix, and the diff shows no remaining unfiltered query on tenant-owned tables.
- `docs/HANDOFF.md` commits the owner's full name, employer and working preferences to the repo. That is fine while the repo is private, but trim it before any outside collaborator or a public repo.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...a4defe74daf4 on 2026-12-08 00:58._

### Verdict
approve

### Findings
None.

### Notes
- The extraction of robot read models into `app/services/robot_views.py` successfully shrank `app/services/robots.py` from 801 to ~643 lines, respecting the shrinking rule for existing oversized files.
- Releasing the FastAPI request session (`db.close()`) before entering the long-lived SSE streaming loop in `stream_case_events` is an excellent safeguard against DB connection pool exhaustion.
- The late-commit lookback mechanism in `read_events` combined with a bounded deque of already-sent event IDs cleanly handles the concurrency race where two transactions on the same case commit out of ID sequence.
- All new tenant-scoped tables (`agent_steps`, `case_events`) carry tenant foreign keys, check constraints, and composite indexes matching the approved schema in `DESIGN.md`.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: no answer within 900 s) - origin/main...c705bc58ebe8 on 2026-12-08 01:18._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/cases.py (`case_brief`) — CLAUDE.md "Code rules" (today-dependent functions): `case_brief()` takes `now` but calls `_case_item(..., date.today(), ...)`. Day-based values such as `days_left` in the `case` event can't be pinned in tests, and the stream tests can't fix them either. Fix: add `today: date | None = None` to `case_brief()` and pass it through from `_render`/`read_events`.
2. **[minor]** api/stream.py:`EVENT_MODELS`, api/schemas_live.py — rule "any API change regenerates `openapi.json`" (the contract the web consumes). `RobotStepEvent` and `CaseStateEvent` are not referenced by any route, so they are missing from `openapi.json`. The SSE route only documents `type: string`, so the web (`web/src/types/api.d.ts`) cannot generate types for `robot_step` and `case` events. Fix: add the event models to the OpenAPI output, for example through `app.openapi_extra` or `components.schemas` in `openapi_export.py`. Or list the exact shapes in `docs/API_CONTRACT_P2.md` and say the web types them by hand.
3. **[nit]** api/stream.py:`stream_case_events` — AGENTS.md "File size" (function ≤ 60 lines). Signature, docstring, setup and the nested `events()` generator together are about 55–60 lines, right at the limit. Fix: move the lifetime/deadline computation into a small helper (e.g. `_lifetime(expires_at)`) so there is some headroom.
4. **[nit]** app/services/robots.py:`cancel` — a function-level import `from app.services.robot_views import may_cancel` creates a runtime import cycle. `robots.py` and `robot_views.py` now import each other, and `cases.py` does the same with `robot_views.case_documents`. Fix: move `may_run` and `may_cancel` into a small module with no service imports. Both `robots.py` and `robot_views.py` can then import it at the top.
5. **[nit]** docs/HANDOFF.md — this file records the owner's full name, employer, local paths and working preferences in a committed file, which is personal information in the repo. Fix: confirm the repo stays private. Otherwise keep the owner's personal details out of the committed file.

### Notes
- Checked and found fine:
  - File sizes: `cases.py` is 295 lines, `seed.py` 212, and `robots.py` and `schemas.py` only shrink.
  - Tenant filters are present on the new queries, and `_promote_next`, `_acquire`, `queue_position` and `record_step` gain tenant filters.
  - `emit()` runs in the same transaction as each change.
  - Migration 0009 matches the models, has a downgrade, and is covered by `HEAD_TABLES`.
  - `tasks:read` has a permission test.
- A role or scope revoked while a stream is open takes effect only at the next reconnect. It is documented in `docs/DECISIONS.md`, and the token-lifetime cap bounds it.
- The look-back window can resend events on reconnect, because `sent` is per connection. This is documented and harmless with upserts.
- Codex review is owed after 2026-12-22 for the `tasks:read` permission and the branch-scoped SSE stream. The AGENTS.md table already lists it.
