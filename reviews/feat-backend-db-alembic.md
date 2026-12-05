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

## Round 2

_Reviewer: claude (fallback: Codex usage limit) - main...e9562ed on 2026-12-06 00:17._

### Verdict
`changes requested`

### Findings
1. **[major]** cli.py:56 (with app/migrations.py:607) — rule 1.2: `seed` calls `init_db()` before `seed_demo(reset=True)`. On a database that `_adopt_unversioned` refuses (`SchemaStateError`), or an MVP database with duplicate branch codes (the `RuntimeError` from 0003), `init_db()` fails first, so `--reset` never runs. `SchemaStateError` is also not caught, so the user gets a raw traceback, and its Arabic message says "use seed --reset", which cannot work. Fix: when `reset` is true, skip `init_db()` and let `reset_schema()` rebuild the schema. Catch `SchemaStateError` and the duplicate-code error in `init`/`seed`/`import` and print the Arabic message. Add a regression test that runs `seed --reset` on a database with unknown tables.
2. **[minor]** app/migrations.py:599-606 — rule 4.3: `_adopt_unversioned` stamps any MVP-shaped database at `0001_baseline` on any backend, but adoption only works on SQLite (the docstrings in 0001 and the test both say SQLite). A Postgres database built by the MVP's `create_all` has default constraint names (`licenses_pkey`, `licenses_branch_id_fkey`). Migration 0003 then fails at `ALTER TABLE assets RENAME CONSTRAINT "pk_licenses"`, partway through the upgrade. Fix: adopt only when `connection.dialect.name == "sqlite"`. Otherwise raise `SchemaStateError` with an Arabic message, or rename the default-named constraints before stamping.
3. **[minor]** app/tenancy.py:1254 — rule 3.2: this adds a new env var, `DEFAULT_TENANT`, which is not documented in `.env.example`. Fix: add a commented `# DEFAULT_TENANT=deraah` entry that explains it must name an existing tenant.
4. **[minor]** .env.example:27 — rule 1.1: the example now defaults `DATABASE_URL` to Postgres. `Copy-Item .env.example .env` followed by `python cli.py seed`, without running `infra.ps1 up` first, now gives a connection error with an empty password. Before this change it worked on SQLite. Fix: say in CLAUDE.md/README that `infra.ps1 up` is now required before `seed`/`init`, or comment out this line and keep the SQLite line as the default.
5. **[nit]** alembic/versions/0002_tenants.py:255 — rule 1.1: `datetime.utcnow()` makes the tenant row's `created_at` depend on when the migration ran. That is harmless, but `sa.func.now()` or a fixed timestamp keeps the migration reproducible and avoids the 3.12 deprecation.
6. **[nit]** commit 3aba99b — rule 7.5: "scope services, API and CLI by tenant **and** deprecate /renewal-jobs" holds two logical changes. Split them in future PRs.

### Notes
- Tenant scoping looks complete for every query and insert in the diff: API, CLI, the checks/dashboard/importer/seed/licenses services, and alert dedupe. `TenantScoped` has no default, so a missing `tenant_id` on an insert fails loudly. Good.
- The migration chain keeps the legacy queue's data: `renewal_jobs` is moved to `legacy_renewal_jobs`, and `cancelled`/`escalated` plus `new_expiry_date` are kept, as the locked decisions require. Every migration has a downgrade, and the SQLite + Postgres model/migration equality test is a strong guard.
- `/renewal-jobs` is only marked `deprecated` and given a new summary, and `openapi.json` was regenerated. Even so, mention the deprecation under breaking/contract changes in the PR description (rule 6.3) so Kimi knows.
- `seed --reset` now drops every table for every tenant, not just demo data. The help text says so, but consider asking for confirmation once real tenant data lives in Postgres.
- I did not run `pytest`: running it was not approved in this session, and the reviewer is not allowed to write files such as the pytest cache. CI must confirm that the `integration` Postgres tests pass.

## Round 3

_Reviewer: claude (fallback: Codex usage limit) - main...92e2b31 on 2026-12-06 00:20._

### Verdict
`approve with nits`

### Findings
1. **[minor]** dashboard/views/upload.py:21, dashboard/views/upload.py:104 — rule 3.1: these two Streamlit queries still don't filter by tenant. The branch picker runs `s.query(Branch).order_by(Branch.code).all()`, and saving runs `s.query(Branch).filter_by(code=...).one()`. This diff makes branch codes unique per tenant (`uq_branches_tenant_id_code`) and scopes every other caller (API, CLI, services). Here, once a second tenant has the same code, `.one()` raises `MultipleResultsFound`, and the picker shows other tenants' branches. These files are not in the diff, but the diff's schema change is what breaks them. Fix: add `tenant_id=current_tenant()` to both queries. That counts as a bug fix, so it's allowed in the frozen `dashboard/`. If you'd rather leave it, list it under "Remaining review findings".
2. **[minor]** app/services/seed.py:51-58 — rule 1.2/1.3: `seed_demo(reset=True)` with `DEFAULT_TENANT` set to anything other than `deraah` deletes all data and only fails afterwards. `reset_schema(engine)` drops every table and commits. Then `ensure_tenant(session, tid)` raises `UnknownTenantError`, because only `deraah` is recreated, by migration 0002. The user ends up with an empty database and an error. Fix: check the tenant before the destructive step (for example, refuse `reset` when `tid != DEFAULT_TENANT_ID`). Add a regression test.
3. **[nit]** alembic/versions/0001_baseline.py:22-58 — rule 4.3: the baseline creates its constraints without names. They only come out as `pk_licenses`, `fk_licenses_branch_id_branches` and so on because `env.py` passes the live `Base.metadata` naming convention to Alembic. Migration 0003 then renames those exact names on Postgres. If `NAMING_CONVENTION` in `app/db.py` ever changes, already-released migrations will produce different names and 0003/0004 will fail. Fix: name the 0001 constraints explicitly (`sa.PrimaryKeyConstraint("id", name="pk_licenses")`, `sa.ForeignKey(..., name=...)`), or add a comment in `app/db.py` that the convention is frozen.
4. **[nit]** app/migrations.py:15-16 — rule 7.2: `SchemaStateError`'s docstring says it means "the database has tables Alembic does not know about". Migration 0003 now also raises it for duplicate branch codes. Fix: change the docstring to "the database is in a state migrations cannot upgrade safely".
5. **[nit]** cli.py:22-24 — the new `app.migrations`, `app.services.tenants` and `app.tenancy` imports come after the `app.services.*` block instead of in sorted order. Fix: sort the imports.

### Notes
- None of the API endpoints check authentication or authorization yet (rule 3.4). The comment in `api/main.py` says this lands in P1 PR 3, so it isn't counted as a finding here. Note it in the PR description so the owner can track it.
- Downgrading migration 0004 drops `new_expiry_date` along with its data. That's acceptable for a downgrade, but it's worth one line in the PR description.
- `.env.example` builds `DATABASE_URL` from `${POSTGRES_*}`. That only works because `python-dotenv` expands variables by default. If `.env` is ever loaded some other way (for example by a shell export script), the URL won't be expanded.
- This branch has only had the `claude` reviewer so far. It doesn't touch auth, roles or tokens, so a Codex review after 2026-12-22 is optional.
