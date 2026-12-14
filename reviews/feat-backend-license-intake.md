# Review: feat/backend-license-intake

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...1e1df9b3d6eb on 2026-12-13 16:49._

### Verdict
changes requested

### Findings
1. **[major]** api/schemas.py:171 — rule 2.5: `api/schemas.py` is explicitly designated as an oversized file that must not grow (`docs/CODE_RULES.md` and `docs/REVIEW_CHECKLIST.md` §2.5). Adding fields to `AssetItem` (+3 lines) and `DashboardSummary` (+2 lines) increased its line count by 5 lines without shrinking it elsewhere. Fix: Move the changed models (or other existing models in `api/schemas.py`) into a separate file (e.g. `api/schemas_assets.py` or into `api/schemas_intake.py`) so `api/schemas.py` shrinks rather than grows.
2. **[minor]** app/extractor.py:330 — rule 2.5: `app/extractor.py` is also listed among the oversized files that must not grow. Adding the intermediate variable `content = path.read_bytes() if data is None else data` added 1 net line to the file. Fix: Inline the expression into `parse_json(_run(provider, path.read_bytes() if data is None else data, mime, build_prompt()))` or extract helper functions to ensure the file does not grow.

### Notes
- Redacting model replies in `app/extractor.py:272` so certificate data is not written to technical logs is a clean implementation of the public repository security rules.
- Multi-tenancy checks, branch scoping, and ownership validation on drafts and status changes are consistently applied across both service and route layers.
- Migration `0017_license_intake` handles check constraints and foreign keys cleanly on both SQLite and PostgreSQL, with safe orphan detection on downgrade.
- Rate limiting for `/api/v1/licenses/extract` correctly routes into the moving-window LLM tier (`RATE_LIMIT_LLM_USER` / `RATE_LIMIT_LLM_TENANT`).

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...00758ec9c0bb on 2026-12-13 17:00._

### Verdict
approve

### Findings
None.

### Notes
- **Oversized files guard:** `api/schemas.py` was appropriately trimmed by moving `AssetItem` and `DashboardSummary` into `api/schemas_assets.py`, honoring the file size constraint that oversized files must only shrink.
- **Security controls:** Content sniffing (`sniff(data)`), random server-generated S3 keys, and omission of raw extractor model output from logs align cleanly with rules 1, 6, 7, and 9 of the security non-negotiables.
- **Audit & Rate limiting:** The new mutating routes (`POST /licenses/extract`, `POST /licenses/drafts/{id}/confirm`, `POST /assets/{id}/status`) are correctly wired into `CHANGING_ROUTES`, audited, and categorized under the user/tenant LLM rate limits.
- **Concurrency & History:** Serializing version creation with `lock_branch` and maintaining historical rows via `superseded_at` / `superseded_by_id` rather than destructive updates preserves multi-version queryability and case safety.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...93b647c4236e on 2026-12-14 09:12._

### Verdict
Approve. No blocker or major finding: the routes are guarded and tenant-scoped, the migration has a working downgrade, the `openapi.json` contract is kept in sync, and the handoff document matches the code (roles, paths, statuses, audit actions, test names). What I found is two minor edge cases and four documentation/behaviour nits.

### Findings

1. **[minor]** `app/services/supersede.py:77-82` (with `:148-152`) — rule 1.1: `running_case()` returns only the first active case among the assets that are about to be archived, while `supersede()` archives *all* of `plan().assets`. Data that predates versions can hold several current licenses of one kind (`current_versions`, line 66-67, and the feature doc §8), and `open_due_cases` opens one case per asset, so a second running case stays open on an archived license — the exact state the module docstring (line 5) says never happens, and with a live case the engine keeps working it. Fix: settle every active case of `found.assets` (loop over the query in `running_case`, apply the same rule, one `case.close`/`case.transfer` row each), or refuse with a 409 naming the cases.

2. **[minor]** `app/services/intake.py:197-200` — rule 3.4 (also the feature's own promise, doc §7 "Ending a case … needs `assets:update`"): the `assets:update` check is made on `supersede.plan()` read *before* the new asset exists, but `supersede()` (line 207) recomputes the plan (`supersede.py:148`) and settles whatever case it finds there. `open_case` (`app/services/case_opening.py:25`-50) does not take `lock_branch`, so a case opened by `run_daily` between the two reads is closed by a plain branch officer with only `assets:create` — silently ending a renewal case, no 403. The `ask` path is safe only because the retry re-reads the plan; the `close` path is not. Fix: let `supersede()` make the permission decision on the plan it actually applies (pass the caller's `assets:update` predicate or principal into `supersede()`/`_settle_case` and raise `SupersedeError`/403 there), instead of checking an earlier snapshot.

3. **[nit]** `api/intake.py:36` — rule 3.1: `db.get(Branch, draft.branch_id)` reads a tenant-owned table without a tenant filter. Benign (the id comes from a draft already validated for tenant and branch scope), but the rest of `app/services/` keeps the filter explicit. Fix: `db.scalars(select(Branch).where(Branch.tenant_id == draft.tenant_id, Branch.id == draft.branch_id)).first()`.

4. **[nit]** `app/services/asset_status.py:45-46` — rule 1.1: re-posting the same status with a different `reason` returns 200 and changes nothing (no new `status_reason`, no `asset.status` row), so a manager who mistyped a suspension reason cannot correct it and gets a success answer. Fix: return early only when both status and reason match; otherwise update `status_reason`, audit, and raise no second alert when the level is unchanged.

5. **[nit]** `app/services/licenses.py:54` — rule 1.1: the new docstring says "The same rules for the reviewed upload and for an imported row", but `app/services/importer.py:142-173` validates a row its own way (`import_aliases`, `_parse_date`) and never calls `field_problems`, so the year range 2000–2100 and "issue after expiry" are not enforced on imports (a `1447` expiry is stored). Fix: either call `field_problems` from `_upsert_license` (part 2 of the feature) or narrow the docstring to the reviewed upload and the deprecated one-step upload.

6. **[nit]** `docs/AUDIT.md:25` — rule 10.2 (documentation contradicting the code): the "Case cancelled" row still says "no operation cancels a case yet … whoever adds it adds `case.cancel`", while `supersede._end_case` (`app/services/supersede.py:111-114`) now writes `case.cancel` and line 40 of the same file lists it. Fix: replace that row with the `case.cancel` entry (actor: user, written in `supersede._end_case`, test `test_asset_versions.py`) so the two rows do not disagree.

### Notes
- Cross-checked `docs/features/license-intake.md` against the code: paths and guards (`assets:create`/`assets:read`/`assets:update`, `license_drafts:manage` for admins), the 400/403/404/409/410/413/415/422/429/502/503 set and their Arabic wording, the audit actions (`license_draft.create`, `asset.create`, `asset.supersede`, `asset.status`, `document.links`, `case.*` with reason `superseded`) and every cited test name match; `openapi.json` staleness is guarded by `tests/test_openapi_export.py::test_committed_contract_is_up_to_date`.
- The behaviour change of `create_from_extraction` (409 when a current license of the kind exists) is handled by both callers: `api/routes_core.py:142` and `cli.py:206`, and the deprecated route is marked `deprecated=True` in the schema, so nothing raises an uncaught `SupersedeError`.
- Authorization additions are least-privilege as documented: `licensing_manager` gains `assets:update`, `license_drafts:manage` stays admin-only, `branch_officer` keeps `assets:create` without `assets:update`; `tests/test_authz_matrix.py` derives its expectations from `POLICY`, so the new routes and role permutations are covered automatically, and none is in the `PUBLIC` list.
- `python cli.py import` can still create a second current license of the same kind (`importer._upsert_license` matches on branch+type+number only, never supersedes); the code survives it (`Plan.assets` is a list), but the feature doc's "Known limits" should mention the CLI import once Excel-through-the-API (part 2) lands.
- Migration `0017` is sound on both engines: constraint/index/FK names follow `app.db`'s naming convention, `documents.case_id` becomes nullable with the `ck_documents_owner` check, and the downgrade refuses to drop documents that have no case instead of deleting them.
