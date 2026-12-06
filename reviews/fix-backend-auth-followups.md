# Review: fix/backend-auth-followups

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...523a706 on 2026-12-06 09:34._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/users.py:175-182 — rule 1.1: `_lock_global_admin_grants` runs `SELECT … FOR UPDATE` with no `ORDER BY`. Two concurrent revokes can lock the same rows in different orders, and Postgres then aborts one of them with a deadlock error. The second revoke should get a clean 409 instead. It also locks on every revoke, including non-admin grants, so all revokes in a tenant run one at a time. Fix: add `.order_by(UserRole.id)` so the lock order is always the same. Optionally, take the lock only when the target grant is a global `admin` grant: load the grant first, then lock, then re-check.
2. **[minor]** app/services/users.py:153-159 — rule 1.2: every `IntegrityError` from the grant insert becomes "المستخدم عنده الدور ده على نفس النطاق بالفعل" (409). That includes FK failures (user or role deleted at the same time) and CHECK-constraint failures, which are not duplicates, so the admin gets the wrong message and the real cause is hidden. Fix: map to `conflict` only when the error names `uq_user_roles_global` / `uq_user_roles_scoped` (check `e.orig` / constraint name). Otherwise re-raise or log the error before mapping it.
3. **[minor]** tests/test_auth_postgres.py:46-55 — rule 8.1: if `assert t.is_alive()` fails, or the thread is still blocked when `join(timeout=30)` returns, `first` is never committed or closed. The worker thread then hangs on the row lock, `outcome["result"]` raises `KeyError`, and the throwaway DB drop can stall. Fix: put `first.commit()/first.close()` in `try/finally`, and assert `not t.is_alive()` after `join` before reading `outcome`.
4. **[nit]** alembic/versions/0006_user_roles_unique.py:16,34 — rule 7.2: the migration reuses `SchemaStateError`, but its docstring in `app/migrations.py:16` says it is for "tables Alembic does not know about". Fix: widen that docstring (e.g. "the database is in a state the migration cannot safely upgrade"), or add a dedicated exception.
5. **[nit]** tests/test_users_access.py:312, 378 — rule 7.1: the `_real` / `_calls` keyword params of `fake` and the `listener` lambda have no type hints. Fix: annotate `_real: Callable[..., object]`, `_calls: dict[str, int]`, and replace the lambda with a typed `def listener(*a: object) -> None`.

### Notes
- `load_principal` now runs a fixed 4 queries and still fails closed: missing region/branch → warning, no grant. Every query filters by `tenant_id`, including the `Role` join. This matches the old `_grant` behavior.
- The duplicate check in migration 0006 groups on `scope_id` with `GROUP BY`, which treats NULLs as equal, so global duplicates are found correctly. Stopping the upgrade instead of deleting rows is right: rule 3.5 means grants are only removed through the audited revoke.
- The `max_length=64` change on `GrantCreate` comes with the regenerated `openapi.json` (rule 6.1). It only tightens validation, but mention it in the PR as a contract change so `web/` knows.
- This PR is listed under "Codex review owed" as mandatory; that entry is correct and must stay until Codex reviews it after 2026-12-22.

## Round 2

_Reviewer: claude (fallback: Codex usage limit) - main...a5e4b5c on 2026-12-06 09:37._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/users.py:166 — rule 3.5 / 1.3: `grant_role` now wraps the INSERT in `session.begin_nested()`. On SQLite with the default pysqlite driver, the repo has no SAVEPOINT workaround in `app/db.py` (no `connect`/`begin` event listeners). The admin request usually runs only SELECTs before this point, so if pysqlite has not opened a transaction yet, the `SAVEPOINT` opens one itself. Releasing that outermost savepoint then commits it, which would commit the `user_roles` row before `audit.record()` runs. If the request then fails or rolls back, the grant would stay without its audit row. This is SQLAlchemy's documented pysqlite behaviour, but I could not run my check because the command needed approval. SQLite is still the default `DATABASE_URL`. `_link_or_create` already used the same pattern before this PR. Fix: add SQLAlchemy's documented pysqlite fix in `app/db.py` for SQLite engines (set `isolation_level = None` on connect and emit `BEGIN` on the `begin` event). Add a test with a file-based SQLite engine that rolls back the outer transaction after a successful `grant_role` and checks that no `user_roles` row is left.
2. **[minor]** alembic/versions/0006_user_roles_unique.py:34 — rule 1.2: the error says to remove the duplicate grants "from the admin screen before upgrading". But the API runs `alembic upgrade head` at startup, so once this code is deployed the admin screen is down until the migration passes, and the operator cannot do what the message asks. Fix: tell them to remove the duplicates on the previous release, or give a supported audited path, such as a CLI command that calls `revoke_role`. Also include the grant ids in the message, not only the user ids, so the operator knows exactly which rows to revoke.
3. **[nit]** app/services/access.py:71 — rule 2.1: `load_principal` now resolves region and branch scope by itself, while `app/services/users.py` still has `scope_target`/`scope_code` (used by `grant_view`) doing the same lookup one grant at a time. If the two drift apart, the admin screen could show a different scope from the one actually enforced. Fix: build `grant_view`/`users_with_grants` on the batched loader, or add a comment in both places pointing to each other.
4. **[nit]** app/services/access.py:89 — rule 7.1 (readability): `Branch.region_id.in_(regions)` passes a `dict`, which works only because it iterates the keys. Fix: pass `regions.keys()` or a set, to match `region_ids` above it.
5. **[nit]** tests/test_auth_postgres.py:31 — rule 8.1: if the first `revoke_role` raises, `first` is never closed and the test database's `DROP DATABASE ... WITH (FORCE)` has to clean it up. Fix: create `first` before the `try` and put `revoke_role` inside it, or use `with Session(pg_engine) as first:`.

### Notes
- The last-admin lock looks right on Postgres. The rows are locked in `id` order (the lock is applied after the sort), only global-admin revokes take the lock, and the grant is re-read after the lock is held. Under READ COMMITTED the recount sees what the first transaction committed. The integration test checks both that the second revoke waits and that it is refused.
- `_is_duplicate_grant` falls back to matching the SQLite message text. On Postgres, a violation without `diag.constraint_name` is re-raised, so it is not reported as 409 by mistake. Good.
- `openapi.json` is regenerated for the new `maxLength` limits. This is a tightening, not a breaking change, but say so in the PR description for the `web/` owner.
- This PR touches `user_roles` and admin locking, so the Codex review is mandatory after 2026-12-22. It is correctly listed in the `AGENTS.md` table.

## Round 3 self-check

_Author self-check on 2026-12-06; claude reviewer unavailable and Codex still over its limit._

- `tests/test_migrations.py`: `test_duplicate_grants_stop_migration_0006` now reads the inserted `user_roles.id` values back and matches `user 7 / grant {second_id}` instead of hardcoding `grant 2`, so it does not depend on sequence state.
- `tests/test_auth_postgres.py`: the first session is opened with `with Session(pg_engine) as first:` and the lock is released in `finally`, so the connection closes even when `commit()` raises.
- Full `pytest` run (256 passed, 8 deselected) and `pytest -m integration` (8 passed) both green.

**Codex review still owed after 2026-12-22** for this auth/`user_roles` change; the pending note above stays until Codex reviews the branch.
