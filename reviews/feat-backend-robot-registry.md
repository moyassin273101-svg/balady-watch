# Review: feat/backend-robot-registry

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...7f54befcde3f on 2026-12-08 09:54._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `app/services/robot_registry.py:~205` — rule: services/audit (atomic, audited changes). `set_robot_operator` creates the user and grants the role before it checks that `account_key` exists. `grant_role` and `create_user` probably commit on their own, so an unknown `--account` raises a 404 but leaves the user and the `robot_operator` grant behind. `tests/test_robot_registry.py` exercises exactly this path (`no_account`). Fix: look up the account right after `ensure_robot_setup`, and before any write, or confirm every step runs in one transaction that is rolled back on error.

2. **[minor]** `app/models/robots.py` + `alembic/versions/0011_robot_registry.py` — "one active robot per step" is enforced only by the check in `_check_unique`. The database has no constraint for it, so two concurrent POST or PATCH calls can both pass and leave two active robots on one step. `definitions_by_step` would then silently pick one. Fix: add a partial unique index on `(tenant_id, account_key, step_key) WHERE is_active`, and map the `IntegrityError` to the existing 409 in `_flush`.

3. **[minor]** `api/admin_robots.py:55` — `GET /admin/robot-definitions` calls `ensure_robot_setup` and `db.commit()`, so a read endpoint writes. This also seeds rows without an audit entry. Fix: leave the seeding to `cli.py check`, seed or init, and have the GET only read. Or document the seeding as intentional.

4. **[nit]** `app/services/robot_definitions.py:version_info` — it runs two queries for every definition, and `_robot_row` and `_out` call it in a loop. This is an N+1 pattern. It is harmless today with about 4 robots. Fix: batch the queries if the robot list grows.

5. **[nit]** `app/authz.py` — the explicit `("admin", "robots", "manage")` entry is redundant with `("admin", "*", "*")`. The comment says it is there for visibility. It changes `permissions("admin")` to `["*:*", "robots:manage"]`, which web may show in `/admin/roles`. Fix: keep it only if that output is intended.

6. **[nit]** `app/services/robots.py` (the `abandon` and `sweep` call sites) — after the `_finish` → `finish_run` rename, the continuation lines are no longer aligned with the opening parenthesis. For example, `finish_run(..., now` is followed by `or datetime.utcnow())` at the old indent. Fix: re-indent these lines.

7. **[nit]** `api/admin_robots.py:REFUSALS` — the shared dict documents 404 on POST and 422 "no action" on PATCH, and `openapi.json` carries it. Fix: use per-endpoint response maps.

### Notes
- Accepting a result with no `contract_version` means a robot can skip the mismatch check by leaving the field out. The docs record this as an owner decision with a diagnostics warning. Set a date, or a follow-up PR, for making the field required.
- The 0011 migration's unique constraint on `(tenant_id, uipath_process_name, action)` will fail `upgrade` on any existing DB that already has duplicate rows. The demo seed is fine, but check admin-edited deployments before rollout.
- The change removes the old behaviour where an adapter no longer deactivated robots it stopped declaring. The tests were updated and the docs (`DECISIONS.md`, `ADDING_A_PORTAL.md`) cover it.
- File sizes are within the rule: `robots.py` shrank to 528 lines and the new files are under 300. No stale references remain to `CONTRACT_VERSION`, `robots._finish` or `robots.record_result`.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...23ea37bad870 on 2026-12-08 10:04._

### Verdict
approve

### Findings
None.

### Notes
- Clean extraction of `robot_registry.py`, `robot_definitions.py`, and `robot_results.py` out of `app/services/robots.py`, keeping the modified file shrinking in accordance with rule 2.5.
- The `feat/backend-robot-registry` branch is correctly listed in the Codex review owed table in `AGENTS.md` (touching permissions, audit, tokens, and robot callbacks).
- Schema migration `0011_robot_registry.py` includes both PostgreSQL and SQLite partial indexes for the single-active-robot constraint, with working downgrade.
