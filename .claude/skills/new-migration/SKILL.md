---
name: new-migration
description: Add or change a database table, column, index or constraint - write the Alembic migration with a working downgrade, keep models equal to upgrade head, set tenant_id, and run the migration tests.
---

# New Alembic migration

Schema changes go through Alembic only. `init_db()`, the CLI data commands and the API
startup run `alembic upgrade head`.

## Steps
1. **Look first.** Postgres MCP (read-only) on the real schema and data, when the stack is up
   (skill `mcp-workflow`). Context7 for the SQLAlchemy/Alembic API you use.
2. **Model** in `app/models/`. A tenant-owned table uses `TenantScoped`; every insert sets
   `tenant_id` and every query filters by it. Names come from `Base`'s naming convention.
3. **Revision:** `alembic revision -m "add x"`. Write `upgrade()` **and** `downgrade()` by
   hand (no autogenerate output left unread). Number it after the last file in
   `alembic/versions/` (`0017_...`).
4. **Both databases.** Unit tests run on SQLite, production on Postgres:
   - use `op.batch_alter_table` where SQLite cannot alter in place;
   - partial indexes need both `sqlite_where` and `postgresql_where`;
   - `audit_log` is append-only (triggers refuse UPDATE/DELETE/TRUNCATE): only ADD COLUMN;
   - never drop data: a retired table is renamed or kept (`legacy_renewal_jobs`).
5. **Data migration** inside the revision: table names from constants, values as bind
   parameters; a semgrep marker needs its reason on the same line (skill `security-checks`).
6. **Tests:** `pytest tests/test_migrations.py -q` (models equal `upgrade head`; the
   round-trip upgrade → downgrade → upgrade). CI repeats it on Postgres
   (`pytest -m integration`, and `alembic upgrade head; alembic downgrade base; alembic
   upgrade head`).
7. **Docs:** add the revision to the migration list in `docs/LAYOUT.md`; a decision that
   changes `docs/DESIGN.md` gets a line in `docs/DECISIONS.md`. A feature's tables go in its
   `docs/features/<feature>.md` (skill `feature-handoff`).

## Never
- Edit a migration that is already on `main`: write a new one.
- Use `localhost` in a Postgres URL (IPv6-first stalls on Windows): `127.0.0.1`.
- Run the app or a migration as a superuser outside the local stack (rule 4).
