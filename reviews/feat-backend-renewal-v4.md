# Review: feat/backend-renewal-v4

**Reviewed by:** round 1: groq (groq/openai/gpt-oss-120b); round 2: gemini (gemini/gemini-3.8-flash); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: groq (groq/openai/gpt-oss-120b) - origin/main...60ff104a5832 on 2026-12-22 11:32._

### Verdict
changes requested

### Findings
1. **[blocker]** app/services/human_tasks.py:84 — rule 1.1: `HandoffError` is raised with only a message argument, but elsewhere it is instantiated with a message and an HTTP status code (e.g., `422`). This will cause a runtime error or an incorrect default status. **Fix:** raise `HandoffError(OWN_ACTION_AR[str(task.step.key)], 409)` (or appropriate code).
2. **[blocker]** openapi.json — rule 6.1: OpenAPI specification files must be generated automatically from the codebase, not edited manually. This diff directly modifies `openapi.json`. **Fix:** Remove the manual changes and implement the corresponding response specifications in the FastAPI route definitions (e.g., using `responses=` in the decorator) then regenerate `openapi.json` via the build process.
3. **[blocker]** tests/test_renewal_v4_flow.py:1 — rule 8.1: The test file lacks required imports (e.g., `from fastapi.testclient import TestClient`, `from sqlalchemy.orm import Session`, fixtures, and any helper utilities). This will cause `NameError` at import time and prevent the test suite from running. **Fix:** Add all necessary imports at the top of the file.
4. **[blocker]** tests/test_robot_registry.py:60 — rule 1.Correctness: The new assertions expect Masar‑related robot steps (`masar_clearance_request`, `masar_clearance_reply`) and a template entry for `("balady_renewal", "masar_main")`. No code changes accompanying this diff add those steps or template mapping, so the tests will fail until the implementation is provided. **Fix:** implement the Masar steps in the robot‑step registry and ensure the template‑kind mapping includes the new entry, or remove the assertions until the feature is ready.
5. **[blocker]** web/src/types/api.d.ts:~120 — rule 1.1: The `"/api/v1/admin/renewal-versions/{template_kind}"` path declares `parameters.path?: never;` but the route contains a path parameter (`template_kind`). This makes the OpenAPI spec invalid and will break client generation. **Fix:** Add a proper path‑parameter definition, e.g.:

   ```ts
   parameters: {
       path: {
           template_kind: {
               description: "Template kind identifier",
               required: true,
               schema: { type: "string" }
           };
       };
       query?: never;
       header?: never;
       cookie?: never;
   };
   ```
6. **[major]** api/main.py:101 — rule 3.1: New admin endpoint `/admin/renewal-versions` is added to the router list but there is no evidence in this diff that the router enforces admin‑only access (e.g., `require("admin")` or `require_global`). Adding the authz entry alone does not protect the route. **Fix:** Ensure `admin_case_settings_router` applies the proper `require`/`require_global` dependency so only admins can access it, or add a test that verifies unauthorized users receive 403.
7. **[major]** app/services/cases.py:1 — rule 8.1: New field `waiting_ar` is added to task view but there are no accompanying unit or integration tests verifying its presence and correctness. Add tests covering both populated and `None` cases.
8. **[major]** app/services/engine.py:1 — rule 8.1: The SLA calculation now incorporates `masar_wait.apply_wait`, yet no tests ensure the combined wait time logic works correctly (e.g., when both SLA and Masar waits are present). Add tests for `_apply_sla` covering various scenarios.
9. **[major]** app/services/robot_registry.py:30 — rule 8.1: New validation logic introduced but no corresponding unit or integration tests were added to verify that steps are correctly rejected when they belong to a different account. Fix: add tests covering matching and mismatching account scenarios, including edge cases where the adapter is missing.
10. **[major]** app/services/templates.py:45 — rule 8.1: Reactivation of an inactive template now deactivates other active templates, but there are no tests ensuring this side‑effect works correctly and does not impact running cases. Fix: add tests that reactivate an old template version and assert that other templates become inactive while existing cases remain functional.
11. **[major]** docs/AUDIT.md:46 — rule 1.Correctness: A new audit action `case_settings.renewal_version` is documented but there is no evidence that the corresponding route is instrumented with audit logging or that `test_audit_coverage.py` (or an exemption) has been updated to cover it.  
   **Fix:** Add audit logging for the renewal‑version‑switch endpoint in the service layer, ensure the route is wrapped with the appropriate `require()` checks, and update `test_audit_coverage.py` (or the exemption list) to include this action.
12. **[major]** openapi.json — rule 7.1: All user‑facing text must be in Modern Standard Arabic. The added `description` fields (e.g., “Successful Response”, “The request body could not be parsed…”, “Missing, invalid or expired token”, etc.) are in English. **Fix:** Translate every description string (including response descriptions and header descriptions) to Arabic while preserving the same meaning.
13. **[major]** tests/test_audit_api.py:218 — rule 8.1: New API behavior must have corresponding tests. The added route `"PUT /admin/renewal-versions/{template_kind}"` is referenced in the test constants but no test exercising this endpoint is present in this file (or elsewhere in the PR). Fix: Add unit/integration tests that call the new endpoint, verify correct permission checks, input validation, business logic, and audit‑log entry.
14. **[major]** tests/test_migrations.py:?? — rule 4.1: Schema changes must be introduced via an Alembic migration with a working downgrade. The HEAD_TABLES list now includes `"case_settings"` implying a new table, but no migration file is shown. Fix: Provide an Alembic revision that creates the `case_settings` table (with appropriate columns, tenant_id, etc.) and ensure the downgrade removes it; run migration tests to confirm.
15. **[major]** tests/test_renewal_v4_flow.py:1 — rule 7.1: The top‑level `assert thresholds() == (3, 7)` is executed on module import rather than inside a test function. This can cause side‑effects and makes the test harder to discover/track. **Fix:** Move this assertion into a dedicated test function (e.g., `def test_thresholds(): ...`).
16. **[major]** tests/test_robot_views.py:53 — rule 2.Layering: The modified assertion filters robots to only those whose account is `"balady_main"`. This hides any Masar robot that might be correctly associated with `"masar_main"` and makes the test pass even if Masar robots are missing. It also couples the test to internal `BALADY.account_of` logic, reducing clarity. **Fix:** assert the full set of expected robots (including Masar ones) or explicitly test the presence/absence of Masar robots rather than filtering them out.
17. **[major]** web/src/types/api.d.ts:~100‑200 — rule 8.1: New API endpoints (`list_versions_admin_renewal_versions_get` and `set_version_admin_renewal_versions__template_kind__put`) are introduced without accompanying tests. According to the checklist, every new behavior must be covered by unit/integration tests. **Fix:** Add tests that exercise both the GET list and the PUT set‑version routes (in‑memory SQLite for unit tests, and an integration test marked appropriately for the Temporal/Postgres path).
18. **[minor]** alembic/versions/0027_case_settings.py:15 — rule 4.1: `updated_at` column is declared `nullable=False` without a server default. If the service layer forgets to set it, inserts will fail. Fix: add `server_default=sa.func.now()` (or ensure the service always supplies a value).
19. **[minor]** api/schemas_case_settings.py:1 — rule 7.1: Module docstring uses a mixed language style (“/admin/renewal-versions (renewal v4 design §a)”). All user‑facing text should be in Modern Standard Arabic. **Fix:** Translate the docstring to Arabic or remove it if not user‑facing.
20. **[minor]** app/services/case_triggers.py:73 — rule 1.2: When `row` is `None` and `trigger == EXPIRING` but `offered` is empty, the function returns `None`. Ensure this edge case is intentional and documented, as the previous implementation also returned `None` but the new wrapper may obscure the intent.
21. **[minor]** app/services/masar_wait.py:71 — rule 8.1: New service functions (`thresholds`, `waiting_ar`, `apply_wait`, `_act`) are added but there are no accompanying unit tests in this diff. Ensure that unit tests covering normal, edge, and error cases (e.g., env var parsing, stage transitions) are added in the test suite.
22. **[minor]** app/cli_renewal.py:13 — rule 7.1: function `renewal_version` arguments are typed as `str` and `int` but default to `None`. Use `Optional[str]` and `Optional[int]` (or remove defaults) to match the type hints. Fix: change signature to `def renewal_version(kind: Optional[str] = typer.Argument(None), version: Optional[int] = typer.Argument(None)) -> None:` and import `Optional` from `typing`.
23. **[minor]** openapi.json:components/schemas/RenewalVersionOut – property `template_kind` has no description.  
   **Fix:** Add a short description (preferably in Arabic) explaining what a “template kind” is.
24. **[minor]** tests/test_renewal_v4_flow.py:13 — rule 8.2: The test uses magic strings like `"العليا"` and `"no_closure"` without constants or comments clarifying their meaning. While not a failure, adding a comment or constant improves readability. **Fix:** Define a constant or comment explaining the purpose of these values.
25. **[minor]** tests/test_users_access.py:38 — rule 7.Code: The admin permissions test now checks for an exact ordered list, adding `"case_settings:manage"`. If the `permissions` function returns a set‑derived list or a different order, the test will be flaky. **Fix:** compare using a set (e.g., `assert set(permissions("admin")) == {...}`) or ensure the function returns the list in the exact order expected.
26. **[minor]** web/src/types/api.d.ts:46 — rule 6.2: The `Retry-After` header is typed as `number`, but OpenAPI header values must be strings. Fix: change the type to `string` (or keep as string and document that it contains a numeric value).
27. **[nit]** api/admin_case_settings.py:1 — rule 7.1: user‑facing text (module docstring) is in English. Fix: translate the docstring to Modern Standard Arabic.
28. **[nit]** api/main.py:101 — rule 7.2: The import order places `admin_case_settings_router` after `admin_robot_clients_router`; for readability it could be grouped with other admin routers. **Fix:** Reorder imports to keep related admin routers together (optional).
29. **[nit]** app/portals/adapters/balady.py:71 — rule 7.1: `template_versions` is passed as a tuple. The codebase convention prefers a list for mutable collections. Fix: change to `template_versions=[BALADY_RENEWAL_V4]`.
30. **[nit]** app/portals/adapters/balady.py:73 — rule 7.1: `extra_accounts` is also a tuple. Align with project style by using a list. Fix: `extra_accounts=[AccountSpec(...)]`.
31. **[nit]** app/services/cases.py:1 — rule 7.1: The helper `_waiting_ar` imports `masar_wait.waiting_ar` inside the function to avoid circular imports, which is fine, but adding a comment explaining the circular‑import rationale would improve readability.
32. **[nit]** app/services/renewal_version.py:31 — rule 7.1: `_adapter` function lacks type hints on its parameters and return type. Add `def _adapter(kind: str) -> PortalAdapter | None:`.
33. **[nit]** app/services/renewal_version.py:36 — rule 7.1: `_row` function lacks type hints on its parameters and return type. Add `def _row(session: Session, tid: str, kind: str) -> CaseSetting | None:`.
34. **[nit]** app/services/templates.py:12 — rule 7.2: The newly added helper `_deactivate_others` lacks a docstring describing its purpose and behavior. Fix: add a brief docstring explaining that it deactivates all other active templates of the same kind for the tenant.
35. **[nit]** app/services/robot_registry.py:31 — rule 7.2: The inline comment could be clearer about why the account key check is needed. Fix: improve comment to explicitly state that a robot step must belong to the same portal account as the request.
36. **[nit]** openapi.json:components/schemas/RenewalVersionSet – property `version` has no description.  
   **Fix:** Add a description (e.g., “The version number to set for the given template kind”).
37. **[nit]** openapi.json – the newly added `waiting_ar` field appears in two schemas but is not listed in the `required` array (intended to be optional).  
   **Fix:** Ensure this matches the intended optionality; if it should be required in any context, add it to the appropriate `required` list.
38. **[nit]** tests/test_renewal_v4_flow.py:22 — rule 7.2: The docstring for `test_an_escalated_reply_step_is_not_finished_with_done` has three double quotes (`""""تم"`) instead of the conventional triple quotes (`"""`). **Fix:** Replace with proper triple‑quoted docstring syntax.
39. **[nit]** tests/test_renewal_v4_pg.py:1 — rule 7.1: test functions lack type hints on their signatures. Add `-> None` to `def test_a_v4_case_runs_its_masar_steps_on_postgres(pg_engine: Engine) -> None:` (already has) and to any helper functions if missing.
40. **[nit]** tests/test_renewal_v4_template.py:1 — rule 7.1: test functions lack type hints on their signatures. Add explicit return type `-> None` to `def test_v4_is_the_masar_steps_then_v3_unchanged() -> None:` and `def test_a_branch_that_jumps_over_an_approval_step_is_refused() -> None:` and `def test_the_adapter_refuses_a_v4_that_skips_the_fee_approval() -> None:`.
41. **[nit]** web/src/schemas/generated/zod.gen.ts:1218 — rule 7.3: The newly added `waiting_ar` field lacks a descriptive comment/documentation. Add a JSDoc comment explaining its purpose and usage.
42. **[nit]** web/src/schemas/generated/zod.gen.ts:1766 — rule 7.3: The new schema `zRenewalVersionOut` and related schemas lack JSDoc comments describing each property. Add comments for clarity and future maintenance.

### Notes
- Reviewed in 23 part(s) of the diff (Groq token limit); every part was reviewed.
- The new admin endpoints correctly enforce tenant‑wide admin permissions via `require_global`.
- The migration adds proper foreign keys and a unique constraint; ensure the downgrade restores the index before dropping the table (already done).
- The added environment variables are documented; consider adding validation elsewhere if they are used in code.
- Verify that the new schemas are referenced in the corresponding router handlers; otherwise the endpoint may return incomplete data.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...54fd4580f773 on 2026-12-22 12:57._

### Verdict
changes requested

### Findings
1. **[major]** api/schemas.py:209 — rule 2.5: `api/schemas.py` is on the list of files already over the limit that must not grow (`docs/CODE_RULES.md` and `AGENTS.md` "File size"). Adding `waiting_ar` to `TaskOut` increased the line count of `api/schemas.py` by 2 lines without moving or removing any existing code. Fix: Move `TaskOut` (or other schema groups) to a separate file (e.g. `api/schemas_tasks.py`), or reduce `api/schemas.py` by at least 2 lines elsewhere to keep it from growing.
2. **[nit]** api/admin_case_settings.py:30 — rule 2.2: Redundant DB queries. `svc.choices()` queries `CaseSetting` for each template kind, but `_out()` queries `CaseSetting.updated_at` a second time for each item. Fix: Include `updated_at: datetime | None` on `svc.Choice` so `choices()` fetches it in the initial query, eliminating the extra lookup in `_out()`.
3. **[nit]** api/admin_case_settings.py:23 — rule 6.2: `REFUSALS` provides descriptions for HTTP 404 and 409 without `"model": ErrorOut`, causing these error responses to lack schema definitions in `openapi.json`. Fix: Add `"model": ErrorOut` to the dictionary for 404 and 409 in `REFUSALS`, then regenerate the API contract.

### Notes
- The audit coverage for the renewal version switch (recording both successful switches and 409 refusals) is thorough and correctly verified in `test_audit_api.py` and `test_renewal_switch.py`.
- TheDeterministic timer handling in `app/services/masar_wait.py` using `max(int((due - now).total_seconds()) + 1, 1)` integrates cleanly with Temporal step engine waits without risking 0 or negative timer loops.
- Multi-tenancy isolation and database migrations for `case_settings` are well-structured and validated against both SQLite and PostgreSQL.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...5c707e12a744 on 2026-12-22 13:40._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/renewal_version.py:123 — rule coderabbit: **Concurrent first switches can fail with an unhandled uniqueness error.** When two admins set the first version of the same tenant and kind at the same time, both requests can read no row and insert one. The second insert violates `uq_case_settings_tenant_id_template_kind`. Nothing in `set_version` or its callers catches that error, so the request fails with a raw database error instead of a controlled result. The data stays consistent, because the failed transaction is not committed. Handle the collision like the other parallel first-insert paths in this repository. Either re-read the row that won the race and apply the update, or return a controlled 409. <details> <summary>Step by step</summary> 1. Request A reads the tenant's `CaseSetting` row for the kind and finds none. (app/services/renewal_version.py:121) 2. Request B reads the same row and also finds none, before A commits. (app/services/renewal_version.py:121) 3. Request A adds a row and flushes it. The insert succeeds. (app/services/renewal_version.py:123-129) 4. **Request B adds a second row with the same tenant and kind and flushes it. The unique constraint rejects it, and `IntegrityError` propagates out of `set_versio
2. **[minor]** app/templates.py:66 — rule coderabbit: **Unknown branch targets crash validation when a step has a negative `seq`.** `outcome_problems` only reports an unknown target when its step has `seq >= 0`. With `seq=-1`, the fallback `0` is not `<= -1`, so the check passes. The next line then indexes `seq_of[target]` and raises `KeyError` instead of returning a problem. Check target membership before the sequence comparison, and keep the `END` exemption. <details> <summary>Step by step</summary> 1. A template defines a branching step with `seq=-1`. Its outcome targets a step key that does not exist. (app/templates.py:39-42; app/templates.py:59) 2. `seq_of.get(target, 0)` returns `0`. The test `0 <= -1` is false, so the first forward-target branch is skipped. (app/templates.py:59) 3. The `elif` runs for the non-`END` target. The approval scan evaluates `seq_of[target]`, and **the missing key raises `KeyError`** instead of appending a problem. (app/templates.py:65-66) 4. Portal validation calls `outcome_problems` directly after its duplicate-seq check. Neither the `StepDef` dataclass nor that check rejects negative `seq` or unknown targets, so the call reaches step 3. (app/portals/base.py:107-110; app/portals/base.py:178-179; app/

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
