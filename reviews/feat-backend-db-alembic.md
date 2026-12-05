# Review: feat/backend-db-alembic

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...a4f3745 on 2026-12-06 00:14._

### Verdict
`approve with nits`

### Findings
1. **[minor]** alembic/versions/0003_regions_assets.py:45 — rule 4.3: `op.rename_table("licenses", "assets")` and the `alerts.license_id → asset_id` rename (line 53) only recreate the tenant FK and index under their new names. Every other constraint keeps the name from the old table: `pk_licenses`, `fk_licenses_branch_id_branches`, `fk_alerts_license_id_licenses`, and in 0004 `fk_renewal_jobs_license_id_licenses` / `pk_renewal_jobs`. Postgres keeps these names after a rename. On SQLite, a batch recreate may produce different names. `compare_metadata` does not compare constraint names, so `test_upgrade_matches_models_and_downgrades` passes anyway. A later migration that drops or changes one of these constraints by its convention name (`fk_assets_branch_id_branches`) will fail on Postgres, or behave differently on each backend. Fix: in 0003/0004, drop and recreate these FKs/PKs under their convention names, the same way you already handle the tenant FK, and reverse that in `downgrade`. Or add a test that checks the reflected FK names against `Base.metadata`.
2. **[minor]** app/services/checks.py:17 — rule 3.1: `_already_alerted` queries `alerts` filtered only by `license_id`, level and date, with no `tenant_id` filter. Ids are global, so this works today. It still breaks the "every query on a tenant-owned table filters by tenant" rule that this PR puts into CLAUDE.md. Fix: pass `tid` in and add `Alert.tenant_id == tid`.
3. **[minor]** alembic/versions/0003_regions_assets.py:38 — rule 4.2 / 1.1: `create_unique_constraint("uq_branches_tenant_id_code", ...)` runs on existing MVP data without checking it first. The MVP schema had no uniqueness on `branches.code`. If a production DB has duplicate codes (for example, branches created by hand or through the API), the upgrade fails partway through on SQLite batch, or the transaction aborts on Postgres. The user gets no clear message. Fix: before creating the constraint, check for duplicates and raise a clear error that names the duplicate codes. Add a test with duplicate codes.
4. **[minor]** app/migrations.py:33 — rule 1.1: `_adopt_unversioned` stamps the baseline whenever the MVP tables are a *subset* of what exists. Suppose a DB has the MVP tables plus, for example, `tenants`, because someone ran a `create_all` from the new models without Alembic. It gets stamped at `0001_baseline`, and 0002 then fails on `CREATE TABLE tenants` with a raw SQL error instead of the Arabic `SchemaStateError`. Fix: adopt only when `tables == _MVP_TABLES`, and raise `SchemaStateError` otherwise. Add a test for the "MVP tables plus extras" case.
5. **[nit]** app/services/tenants.py:12 — rule 1.2: `ensure_tenant` creates any missing tenant without telling anyone. `import_excel` calls it (app/services/importer.py:109), so a typo in the `DEFAULT_TENANT` env var quietly creates a new tenant and imports rows into it. Fix: create only `DEFAULT_TENANT_ID` here (or only from `seed`). For any other unknown id, raise an Arabic error.

### Notes
- `seed --reset` now runs `reset_schema`, which drops **every** table for **every** tenant in whatever `DATABASE_URL` points at. `.env.example` now points that at Postgres by default. That is fine for dev, but a one-line warning in the CLI help or README would make it safer.
- The commit message "default DATABASE_URL to Postgres" describes `.env.example`. The code default in `app/db.py:13` is still SQLite. This works because `app/__init__.py` loads `.env` with `${VAR}` interpolation, but the wording is a bit misleading.
- The `/renewal-jobs` deprecation (`deprecated: true` plus the new summary) is in `openapi.json`. Mention it in the PR description as a contract change for `web/`, per rule 6.3, even though it is not breaking.
- The API endpoints still have no authentication or authorization (rule 3.4). This PR did not introduce that gap, and the code comments defer it to P1 PR 3. Keep it on the list for that PR.
- The tests cover the main risks well: models match `upgrade head` on SQLite and Postgres, MVP data survives the upgrade, the downgrade round-trip works, and the tenant-isolation tests pass.
