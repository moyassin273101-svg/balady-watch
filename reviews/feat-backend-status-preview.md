# Review: feat/backend-status-preview

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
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

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...1f96b0aa5fab on 2026-12-17 14:54._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `docs/LAYOUT.md:4` — code rule (LAYOUT.md line 4: "a PR that adds a module adds its line here"): the diff adds `app/services/status_plan.py` and `GET /api/v1/assets/{asset_id}/status-preview`, but `docs/LAYOUT.md` is not updated (`services/` list at lines 52–118 has no `status_plan.py`; line 91 still describes `asset_status.py` with `set_status()` only; line 135 still lists `intake.py` as `/assets/{id}/status|documents`). Fix: add `status_plan.py  plan_for_status(), unchanged_plan(): what a status change does (docstring, steps, robots, running case); writes nothing`, mention `preview_status()` on the `asset_status.py` line and `/assets/{id}/status-preview` on the `intake.py` line.

2. **[nit]** `app/services/case_triggers.py:77-82` — checklist 8.1 (new behavior has tests): the new `create=False` missing-row default is implemented only for `EXPIRING` (`return (offered[0], None) if trigger == EXPIRING and offered else None`), yet no caller ever passes `EXPIRING` with `create=False` (`plan_for_status` only asks for `suspended`/`cancelled`), so the branch is dead and untested; it also assumes `templates_for(asset_kind, EXPIRING)[0]` is the same template `ensure_defaults` picks via `reversed(_allowed_all(trigger))`. Fix: either drop the `EXPIRING` special case (return `None` for a missing row in read-only mode) or add a test asserting the read-only default equals the row `ensure_defaults` creates for a new tenant.

3. **[nit]** `api/intake.py:156-169` — rule 3 (authorization/audit parity): `preview_asset_status` does not call `audit_target(request, "asset", asset_id)` while its sibling `set_asset_status` (line 146) does. A 403 raised in the service (`_changeable`) would be recorded in `access.denied` as entity `route` with no id (the asset id only inside `after.params`), instead of `asset <id>`. Today the role guard (`require`) fires first, so this is consistency only. Fix: add `audit_target(request, "asset", asset_id)` before the `try`.

4. **[nit]** commit `1f96b0a` — checklist 7.5 (one logical change per commit): the commit message mixes a `test:` change and a `docs:` change ("test: …; docs: …"). Fix: keep one prefix per commit next time (not worth rewriting the branch now).

### Notes
- I traced the preview/change parity for the paths that matter and it holds: link enabled/disabled, branch inactive, running renewal beside a new suspension/cancellation case, running case of the same situation (`SAME_RUNNING_AR`/`STAYS_AR`), back to `active` (prefers the situation it leaves), and a tenant with no `CaseTrigger` rows. Note `open_for_status` now goes through `active_link(create=False)`, so a status change no longer creates the default rows as a side effect (harmless: `GET /admin/case-triggers` and `open_due_cases` still do).
- `app/services/status_plan.py:85` computes `human_fallback` only for `step.type == "robot"`, while `robot_definitions.is_robot_step()` also treats an `agent_check` step with a `robot_*` strategy (`verify_payment`) as robot-served. The two situation templates have only `robot`/`human` steps today, so it is latent only if a status template ever gains such a step.
- `docs/features/license-intake.md` "Status preview" says the preview and the change "cannot differ"; they share one plan function, but they are two requests, so a link change or a newly opened running case in between reaches the change (the missing-reason 422 is already called out there). Consider softening the wording.
- Checklist 9/10 items that live in the PR body (MCP verification evidence, "Security review (Claude, extra layer)", the review rounds file) cannot be checked from the diff; this appears to be round 3 of 3, and no finding above is a blocker or major.
- Rejections: `preview_asset_status: (404, 409)` in `api/errors.py` matches the route name; 403/422/429/503 come from `document_errors` and the authz matrix auto-discovers the new GET; the generated `openapi.json`, `api.d.ts` and `zod.gen.ts` are the only `web/` files touched, and the new route's refusals/tests match the handoff table.
