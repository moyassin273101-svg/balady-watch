# Review: feat/backend-rpa-bridge

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...d535ee375ac1 on 2026-12-07 15:04._

### Verdict
changes requested

### Findings
1. **[major]** app/services/robots.py (`heartbeat`, `launch`, `request_run`, `list_case_runs`) — rule 1.3: `sweep()` only flushes. When the same request then raises a `RobotError` (e.g. `heartbeat` on a run that `sweep` just failed with `TAB_CLOSED`, or `launch` on a run that just expired), the exception skips the commit. The `TAB_CLOSED`/`LOCK_TIMEOUT` finish and the next queued run's promotion are lost when the session closes, if `get_db` does not commit. The web then keeps seeing a `ready` or `running` run. Fix: commit the sweep before raising, or commit in a `finally`. Alternatively make `sweep` take `commit=True` as `account_queue` and `diagnostics` do. Add a test: heartbeat after the timeout returns 409 and the run is `failed` in a fresh session.

2. **[major]** app/services/robots.py (`record_step`, `record_file`) / api/robots.py (`robot_step`) — rule 3.7: the screenshot is checked only by the client-supplied `Content-Type`. `record_file` also checks the `%PDF` magic bytes, but PNG/JPEG content is never checked, and the bytes go to S3 with the claimed type. The pre-signed URL then serves that content to browsers. A holder of a callback token (which passes through the operator's browser, per the DECISIONS trade-off) can store arbitrary bytes labelled `image/png`. Fix: check the PNG (`\x89PNG\r\n\x1a\n`) and JPEG (`\xff\xd8\xff`) signatures. Add a test with GIF or HTML bytes sent as `image/png`. The existing test sends `b"\x89PNG fake"` and would need real headers.

3. **[minor]** app/services/robots.py (`abandon`, `callback_run`) — rule 3.1: `session.get(RobotRun, run_id)` is not filtered by `tenant_id`. The token hash compare limits the exposure, but the project rule is to filter every query on a tenant-owned table. Fix: use the tenant-less lookup only to read the run's `tenant_id`, then re-select with an explicit tenant filter. Or document the exception where token auth replaces tenant context.

4. **[minor]** app/services/robots.py (`diagnostics`, `account_queue`) / api/robots.py (`get_robot_diagnostics`) — rule 3.4: `GET /robots/diagnostics` needs only `robots:read`, which every role holds. That includes `viewer` and a branch-scoped `branch_officer`. The response lists every account's Nafath owner and robot operator (name and email) and the config, regardless of branch scope. Fix: restrict diagnostics to admin, licensing_manager and robot_operator (a new `robots:diagnose` action). Or drop the people fields for callers who lack a global scope.

5. **[minor]** app/services/robots.py (`_finish`, `record_result`) — rule 1.1: a `done` result with missing output keys only logs a warning, and the task still moves to `checking`. Nothing runs `agent_check` until P2.3, so the task can stay in `checking` with no `request_number`, and `launch_body` later reads an empty `request_number` for the next run. Fix: fail the run with `SYSTEM_ERROR` when required keys are missing, or leave it explicit and tested.

6. **[minor]** app/models/robots.py:`RobotRun`, alembic/versions/0008_robot_runs.py — rule 4.3: `robot_runs.mode` and `robot_runs.provider` have no CHECK constraint, although `robot_definitions` does. `RobotRunStep.status` has one. Fix: add the two constraints to the model and the migration, and keep the migration test green.

7. **[minor]** app/services/robots.py:`_acquire`/`sweep` — rule 3.3: the callback token has no expiry of its own. It lives until the run finishes, and a `ready` run can sit for up to `RPA_START_TIMEOUT_MINUTES`. Because the run states and the sweep bound it, this is acceptable. Please state the bound in the docs, or store a `callback_token_expires_at`.

8. **[nit]** api/cases.py — `get_asset_kinds` is defined between `Limit` and `Offset`, which splits the module's constants. `app/services/robots.py` also imports the private `_person` from `app.services.cases`. Fix: move the route below the constants, and export `_person` without the underscore.

9. **[nit]** app/services/robots.py:`run_item` — `queue_position` runs one COUNT query per item, so `/portal-accounts/{key}/queue` and diagnostics make N+1 queries. Fix: compute positions once from the ordered list.

### Notes
- The branch includes earlier commits that look like other PRs: `98e356b` (pre-commit and `tests/test_hooks.py`) and `061632e` (tenant filter, "#13 round 3"). If they are not merged yet, say in the PR description that this is stacked on them.
- `grant_role` needs the `robot_operator` row in `roles`. Only `ensure_roles` creates it, from `seed`, `create-admin` and similar paths, and migration 0008 does not. On an existing database an admin cannot grant the new role until one of those has run. Call `ensure_roles` from the grant/startup path, or seed the role in the migration.
- `ASSET_KINDS`, `LICENSE_TYPES`, `TYPE_ALIASES` and `PROMPT` are removed. A grep of `*.py` found no remaining users. The checklist asks the PR description to call out the API change: `kind` and `asset_kind` filters go from a fixed enum to a string, and unknown kinds now return 422 from the handler.
- The attended flow depends on `heartbeat`/`abandon` from the web (Robot JS tab), so the first spike should confirm that `sendBeacon` with `text/plain` works across origins against the CORS config.
- A `done` run moves the task to `checking`, but nothing consumes that state until P2.3/P2.4, so robot steps stay in `checking` for now.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...9b256a9e4e35 on 2026-12-07 15:11._

### Verdict
approve with nits

### Findings

1. **[minor]** `.env.example` (`app/services/robots.py`, `rpa_settings()`) — rule 3.2: `rpa_settings()` reads `RPA_MOCK_STEP_SECONDS`, but `.env.example` doesn't list it. Fix: add the variable to `.env.example` with a default and a one-line comment, like the other `RPA_*` settings.

2. **[minor]** `app/services/robots.py` (`ensure_robot_setup`) — rule 1.1: the function only creates `robot_definitions` rows that are missing. If an adapter later changes a robot's fields (entry point, timeouts, extraction hints), existing rows keep the old values. The template path avoids this with versioned rows in `ensure_template`. Fix: upsert the adapter-owned fields on every call, or version the definitions the same way templates are versioned. Add a test that changes an adapter field and checks the row follows.

3. **[minor]** `api/robots.py` (`list_case_runs`, `account_queue`, `diagnostics`) — rule 2.1: these GET endpoints call `sweep()`, which commits writes (`LOCK_TIMEOUT`, ready-expiry, stale-running transitions). A read-only permission such as `robots:read` can therefore change state, and the effect is not audited. Fix: run `sweep()` from a scheduled job or the Temporal activity and have the GETs only read. If lazy sweeping is intended, say so in the docstring and write an audit row for each transition.

4. **[nit]** `app/services/robots.py` (`_token_run`) — rule 3.1: the run is looked up by id with no tenant filter, and the tenant is then taken from the row. This is safe because the token hash must also match, but it breaks the "filter by tenant on every query" rule. Fix: add a comment saying the callback is authenticated by token rather than by tenant, or filter by the tenant slug carried in the callback URL.

5. **[nit]** `app/services/robots.py` (`cancel`) — rules 2.1 and 3.4: the check against `MANAGER_ROLES` and `principal.grants` sits inside the service, not in `app/authz.py`. Fix: move the "may cancel another user's run" decision into `Principal.can()` or an authz action such as `robots:cancel_any`, so all role logic stays in the Casbin policy.

6. **[nit]** `api/robots.py` (`robot_step`) — rule 3.7: the `meta` form field has no size cap, and a robot-controlled value is stored. Fix: reject values over a few KB and parse them as JSON with a clear error.

### Notes
- `POST /rpa/runs/{id}/abandon` is unauthenticated by design (`sendBeacon` can't send headers) and is guarded only by the launch token. That token is hashed, bound to the run and expires with it, so it meets rule 3.3. A rate limit at the proxy would add a second layer.
- The robot callback token stays valid for the whole `ready`/`running` window and is not one-time. The docs justify this because the robot posts many steps. I accept it given the per-run binding and the expiry.
- Positives: tenant filters on all tenant-owned queries, SHA-256 token storage, the partial unique indexes enforcing the account lock and one active run per task, admin changes audited, migration 0008 with a working downgrade, and `openapi.json` regenerated.
- This review is based on the supplied diff and `docs/REVIEW_CHECKLIST.md`. Findings are cited by file and function, not by line number.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...e35bfb715cc2 on 2026-12-07 15:16._

### Verdict
changes requested

### Findings

1. **[major]** api/robots.py (`robot_step`, `robot_file`, `abandon_robot_run`) — rule: security / unauthenticated endpoints. The callback and beacon endpoints take no Keycloak token, and the token check runs inside the handler body. FastAPI parses the multipart `Form`/`File` params before the handler runs, so an anonymous caller can post an arbitrarily large body to `/rpa/runs/{id}/steps` or `/files` before any token is checked. `abandon` also does `await request.body()` with no cap, even though `AbandonBody.token` is `max_length=200`. Fix: reject early on `Content-Length` (for example a small ASGI middleware or dependency scoped to `/rpa/*` and `/robot-runs/*/abandon`, with a cap of about 11 MB for callbacks and 1 KB for abandon). For abandon, read at most about 1 KB. Also check the Bearer token header against the run before the multipart body is consumed.

2. **[minor]** app/services/robots.py (`_acquire`, `_promote_next`, `queue_position`, `account_queue`, `diagnostics`, `record_step`) — rule: CLAUDE.md "filter by tenant in every query". These `RobotRun` and `RobotRunStep` queries filter only by `portal_account_id`, `run_id` or `id`, with no `tenant_id`. The ids are unique, so this is not a leak today. It still departs from the stated rule, and the same diff fixed this class of gap in `app/services/cases.py` (the case-list task subqueries). Fix: add `RobotRun.tenant_id == tid` (or `run.tenant_id`) to these queries.

3. **[minor]** app/services/robots.py (`record_step`, `record_file`) — rule: robot contract §5. A step `seq` is accepted for any action, since only `seq in STEP_BY_SEQ` is checked. A `download_license` run can post `check_existing_request` or `submit_request`. `record_file` doesn't check that the run's action is `download_license`. Fix: reject a `seq` not in `steps_for(run.action)`, and allow files only for actions that produce them.

4. **[minor]** docs/API_CONTRACT_P2.md (`POST /robot-runs/{id}/abandon`) — rule: docs/code consistency. The heading says `· robots:run`, but the endpoint has no permission dependency; the launch token is the credential. The text below the heading says this, but the heading contradicts it. Fix: change the heading to "no Keycloak auth, launch token".

5. **[minor]** app/services/robots.py (`list_case_runs`, `run_item`, `queue_position`) — rule: performance. Each run in a case list triggers several lazy loads (`definition`, `account`, `requester`, `case.asset.branch`) plus a `queue_position` count query. Fix: use `joinedload`/`selectinload` for those relations, and skip `queue_position` for non-queued runs (it already returns early, but only after the run is loaded).

6. **[nit]** app/authz.py — The comment "Migration 0005 seeds the same list" for `ROLES` is now stale, because `robot_operator` exists only in code and is created lazily by `ensure_roles` in `grant_role`. Fix: update the comment, or add a migration that seeds the role.

7. **[nit]** app/services/robots.py (`ensure_robot_setup`) — Robot definitions removed from an adapter stay `is_active=True` in the DB. Fix: deactivate definitions whose key is no longer in any adapter.

### Notes
- This diff includes unrelated work: the `.githooks/pre-commit` MERGE_HEAD guard with `tests/test_hooks.py`, and the tenant-filter fix in `app/services/cases.py` from the #13 round. They are in separate commits, but they widen what reviewers have to cover in this PR.
- `sweep()` writes (fails runs, promotes the next one) from GET endpoints. The docstring justifies this until the Temporal timer lands in P2.4. Concurrent sweeps are safe because of the partial unique index.
- The `ASSET_KINDS`, `LICENSE_TYPES`, `TYPE_ALIASES` and `PROMPT` removals have no remaining references in `*.py`, so those removals are clean.
- Tokens are hashed with SHA-256 and compared with `hmac.compare_digest`. The migration has a working `downgrade`, and `0008` matches the models. Both are good.
- I reviewed from the diff and one grep for removed names. I did not read `docs/REVIEW_CHECKLIST.md`, so the rule references above are from CLAUDE.md and general practice, not checklist numbers.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...7ba52e39e7a8 on 2026-12-07 23:05._

### Verdict
owner approval

### Reason
Round 3 major (unbounded body on token-only endpoints) fixed in 7ba52e3: BodyCapMiddleware + tests; 387 passed

### Approved commits
- 7ba52e3 fix: review round 3 - cap bodies of token-only endpoints, steps and files per action

### Findings
None.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...d58d65c1ab35 on 2026-12-07 23:42._

### Verdict
owner approval

### Reason
Test-only fix d58d65c: chmod the copied pre-commit hook so tests/test_hooks.py passes on Linux CI

### Approved commits
- d58d65c test: make the copied pre-commit hook executable so hook tests run on Linux CI

### Findings
None.
