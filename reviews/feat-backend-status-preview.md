# Review: feat/backend-status-preview

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...c8019c3b736e on 2026-12-17 14:24._

### Verdict
approve

### Findings
None.

### Notes
- `app/services/status_plan.py` neatly couples `plan_for_status` with `case_opening.open_for_status`, ensuring the preview and actual case opening logic cannot drift out of sync.
- Both generated web contract artifacts (`web/src/types/api.d.ts` and `web/src/schemas/generated/zod.gen.ts`) along with `openapi.json` are cleanly synchronized with the new endpoint and schema changes.
- Authorization and tenancy scopes (`assets:update` Casbin guard, branch scoping, and cross-tenant checks) are rigorously enforced and tested.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...683e8daafd61 on 2026-12-17 14:47._

### Verdict
approve with nits

### Findings
1. **[minor]** tests/test_status_preview.py:204 — rule 8.1: the new read-only path is not tested where it matters. Every preview test in this file runs only after `rows()`/the `world` fixture has seeded all `CaseTrigger` rows, so the `row is None` branch of `case_triggers.active_link(..., create=False)` (app/services/case_triggers.py:76-82) is never exercised — even though `case_opening.open_for_status` now relies on it for every status change (previously it called `ensure_defaults`). In addition, the only "writes nothing" assertion goes through the route, whose `db.rollback()` (api/intake.py:168) discards any write `plan_for_status` might make, so a regression back to `create=True` would still show unchanged table counts. Fix: add a unit test on `status_plan.plan_for_status`/`asset_status.preview_status` for a tenant with no `CaseTrigger` rows (assert the default plan for `suspended`/`cancelled` is alert-only, `CaseTrigger` count stays 0, and `open_for_status` opens no case), and keep the HTTP test for the route.
2. **[nit]** docs/features/license-intake.md:45 — rule 10.2: the handoff says the preview is "refused exactly as the change (404 / 403 / 422 / 409)" (also lines 129-130 "the preview and the change cannot differ", and app/services/status_plan.py:114 docstring). `set_status` also refuses 422 when `reason` is missing for `suspended`/`cancelled` (app/services/asset_status.py:67-68); the preview has no `reason` parameter, so a 200 preview can be followed by a 422 on the change. Fix: say "the same 404 / 403 / 422 (bad status) / 409 `asset_archived` refusals; the reason requirement applies to the change only".
3. **[nit]** tests/test_status_preview.py:97 — rule 8.1: `str(robot_id) not in str(robot_step)` is a fragile way to prove no robot id leaks. The serialized step contains `'seq': 1` (and another value can be 2), so on any fixture where the created robot's id is 1 or 2 the assertion fails although the response is correct; the exhaustive key check on lines 94-96 already proves no id/key is present. Fix: drop the clause or assert `robot_id not in robot_step.values()` (and `"balady_main" not in json.dumps(plan)` for the account key).

### Notes
- `open_for_status` now reads the link with `create=False`, so a status change no longer has the side effect of seeding the tenant's default `CaseTrigger` rows (previously `ensure_defaults` ran inside it). `GET /admin/case-triggers` and `open_due_cases` still seed them and the defaults are unchanged, so this looks harmless — worth confirming nothing relied on that side effect.
- `db.rollback()` at api/intake.py:168 is safe only because `StatusPlan` carries plain values (`public()` never touches the session). Transaction control belongs in `asset_status.preview_status`/`status_plan`, or the rollback can be dropped; leaving a rollback in the router hides whether the service itself is write-free.
- The new GET route is guarded by `require("assets", "update")` and is covered by the automatic route × role matrix, so rule 12 is satisfied; preview 403s are audited by `api/audit_denied.py` with entity `"route"` (no `asset_id` in `PARAM_ENTITIES`), unlike `POST /status`, which calls `audit_target(request, "asset", asset_id)` — the asset id is still recorded in `after.params`.
- `docs/features/case-triggers.md` was not touched; the `create` flag changes no admin-visible behaviour, so no update is needed.
