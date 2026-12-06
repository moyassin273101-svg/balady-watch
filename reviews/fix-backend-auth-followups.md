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

## Author self-check (not a review round)

_Author self-check on 2026-12-06; claude reviewer unavailable and Codex still over its limit._

- `tests/test_migrations.py`: `test_duplicate_grants_stop_migration_0006` now reads the inserted `user_roles.id` values back and matches `user 7 / grant {second_id}` instead of hardcoding `grant 2`, so it does not depend on sequence state.
- `tests/test_auth_postgres.py`: the first session is opened with `with Session(pg_engine) as first:` and the lock is released in `finally`, so the connection closes even when `commit()` raises.
- Full `pytest` run (256 passed, 8 deselected) and `pytest -m integration` (8 passed) both green.

**Codex review still owed after 2026-12-22** for this auth/`user_roles` change; the pending note above stays until Codex reviews the branch.

## Round 3

_Reviewer: claude (fallback: Codex usage limit) - main...7cdf0de on 2026-12-06 13:34._

### Verdict
`approve with nits`

### Findings
1. **[minor]** alembic/versions/0006_user_roles_unique.py:39 — rule 1.2: when migration 0006 finds duplicate grants, it stops and tells the operator to revoke the extra copies through `DELETE /admin/users/<user>/roles/<grant>`. That advice fails in the likeliest case: the only admin holds two copies of the global admin grant. `revoke_role` (app/services/users.py:219, and the same check on `main`) only counts *other* users through `_other_active_global_admins`. It does not see the user's second copy, so the revoke returns 409 "لازم يفضل مدير نظام واحد على الأقل". The operator is left stuck: the upgrade is blocked and the documented fix is refused, so the only way out is a raw SQL `DELETE` that is not audited. Fix: in the last-admin check, also allow the revoke when the same user still has another global admin grant (for example, count global admin grants excluding `grant.id` instead of users excluding `user.id`). Ship that on the running release before 0006, or say in the error message what to do for this case.
2. **[nit]** app/services/users.py:205-218 — rule 1.1: `user.is_active` in the last-admin check is read before `_lock_global_admin_grants` takes the lock. There is no deactivate endpoint today, so nothing can go wrong yet. Once deactivation exists, it must take the same lock, or this check could act on a stale flag. Fix: add a comment saying any future `is_active` change must call `_lock_global_admin_grants`, or re-read the user after taking the lock.
3. **[nit]** app/services/access.py:71-73 — rule 2.1: `load_principal` now copies the scope resolution rules that `users.scope_target` also implements; both docstrings say "keep in step". If one changes and the other doesn't, the admin view and enforcement can disagree. Fix: acceptable for performance, but add a unit test asserting that `grant_view` and `load_principal` agree on scope codes for global, region, branch and missing-target grants.

### Notes
- The SQLite savepoint fix (`fix_sqlite_transactions`) is SQLAlchemy's documented recipe and has a file-DB regression test. The in-memory `StaticPool` fixture leaves it off on purpose, and the comment explains why.
- `_is_duplicate_grant` decides 409 vs. re-raise from Postgres `diag.constraint_name`, falling back to the SQLite message prefix. Both backends are tested, and other integrity errors (foreign key, CHECK) are correctly re-raised instead of reported as duplicates.
- Concurrency tests (admin lock, unique indexes on Postgres) are correctly marked `integration` and use a throwaway database. The admin-lock test always commits to release the lock.
- `openapi.json` was regenerated for the new `max_length` limits on `GrantCreate`. The 422 status for overlong `role` / `scope_code` is a small breaking change for clients; mention it in the PR description (rule 6.3).
- This branch is correctly listed as **owing a mandatory Codex review** after 2026-12-22 in `AGENTS.md`.
