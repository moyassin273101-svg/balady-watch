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
