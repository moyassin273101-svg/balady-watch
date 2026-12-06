# Review: feat/backend-auth-keycloak

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...2b0df08 on 2026-12-06 08:46._

### Verdict
`approve with nits`

### Findings
1. **[minor]** api/main.py:486 — rule 3.4: `GET /regions` filters by tenant but not by the user's scope. A `regional_manager` limited to `central` can still list every region in the tenant. `test_regions` only covers a global viewer and an officer who gets 403, so this case is never tested. Fix: when `principal.branch_scope("regions", "read")` is not `None`, return only the regions of the user's region-scoped grants or of the branches in scope, and add a test with a region-scoped user.
2. **[minor]** app/services/users.py:162 (`scope_code`) and app/services/access.py:904 (`_branch_ids`) — rule 1.2 and rule 3.1: `user_roles.scope_id` has no foreign key, and `scope_code` uses `session.get(Region|Branch, scope_id)` with no tenant filter and no `None` check. If a granted region or branch is ever deleted or renumbered, `.code` raises `AttributeError`. That happens inside `load_principal`, so every request from that user fails with a 500 instead of a clear message. Fix: filter by `tenant_id`. If the row is missing, either skip the grant (and log it) or return a clear error. Also consider a check or trigger that keeps `scope_id` valid.
3. **[minor]** app/services/users.py:1202 (`create_admin`, the "already admin" query) — rule 3.1: the `UserRole`/`Role` query filters by `user_id` but not by `tenant_id`, and CLAUDE.md says every query on a tenant-owned table filters by tenant. It happens to be safe because `user_id` is globally unique, but it breaks the stated rule. Fix: add `UserRole.tenant_id == tid` (and `Role.tenant_id == tid`).
4. **[minor]** tests/test_auth_api.py:33 — rule 8.5: the `world` fixture builds expiry dates with `date.today()`, and `/check` then runs `run_checks` on the real clock. The results can differ depending on the day the tests run. Fix: use a fixed date (e.g. `TODAY = date(2026, 12, 6)`) and monkeypatch or pass `today` where the endpoint path allows it.
5. **[minor]** api/admin.py:223 — rule 7.1: `_grant(db: Session, grant) -> dict` has no type on `grant` and returns a bare `dict`. Several new test helpers also lack hints: `FakeVerifier.verify -> dict`, the inner `_grant` in the `grant` fixture (no return type), and `api_client(session_factory, monkeypatch, tmp_path)` (no parameter or return types). Fix: annotate with `grant: UserRole -> dict[str, Any]` and type the fixture parameters and returns.
6. **[nit]** app/services/users.py:1181 — rule 1.1: the last-admin guard counts every active global-admin grant, including the one being revoked, and ignores whether the target user is active. With one active admin and one deactivated admin, revoking the deactivated admin's grant is wrongly refused. Fix: refuse only when the target user is active, and count the other active global admins, excluding this grant.
7. **[nit]** app/models/auth.py:794 — rule 3.5: `User.roles` uses `cascade="all, delete-orphan"`. If a user is ever deleted through the ORM, their grants are deleted with no `audit_log` entry. No endpoint deletes users today. Fix: drop the cascade, or make sure any future user deletion goes through `users.revoke_role` / an audited service.

### Notes
- This PR touches Keycloak JWT verification, Casbin and `user_roles`, so the Codex review is **mandatory** after 2026-12-22, as already listed in AGENTS.md.
- I could not confirm locally that `openapi.json` is up to date with the new `/me`, `/regions` and `/admin/*` endpoints (`is_up_to_date()` needs approval to run). CI's export check will cover it.
- `seed --reset` calls `reset_schema`, which downgrades through 0005 and so drops `audit_log` with its triggers. That is fine for demo data, but it should never be wired to a production path.
- When the realm has `registrationAllowed: false`, linking a pre-registered user by verified email is safe. If self-registration or social login is ever turned on, look at this again.
- Region-scoped grants are worked out from `branches.region_id` on every request. Moving a branch to another region changes access at once, with no `audit_log` entry, which may deserve an audit event in P2.

## Round 2

_Reviewer: claude (fallback: Codex usage limit) - main...2353047 on 2026-12-06 08:50._

### Verdict
`approve with nits`

### Findings
1. **[minor]** app/services/users.py:1266 (`sync_login`, new-user branch) — rule 1.2: the first sign-in of an unknown user is not safe under concurrency. The web app usually fires several requests in parallel right after login (`/me`, `/branches`, …). Each one calls `sync_login`, misses on `keycloak_sub`, and INSERTs a new `User`. Every request after the first then hits `uq_users_keycloak_sub` (or `uq_users_tenant_id_email`), and `get_principal` turns the unhandled `IntegrityError` into a 500. The link path (pre-registered user) has a softer form of the same race: it writes duplicate `user.link` audit rows. Fix: wrap the insert/link in a savepoint (`session.begin_nested()`). On `IntegrityError`, roll back to the savepoint and re-query by `sub`. Add a test that simulates the second insert.
2. **[minor]** api/admin.py:218 (`_user_out` → `user.roles` → `grant_view` → `scope_target`) — rule 3.1: `GET /admin/users` loads grants through the `User.roles` relationship, which has no `tenant_id` filter. It also runs one or two queries per grant (N+1). This is safe today because `user_id` is globally unique, but it breaks the "every query filters by tenant" rule that the service layer follows elsewhere. Fix: load the tenant's grants in one query (`UserRole` filtered by `tenant_id` and `user_id IN (...)`), resolve the region and branch codes in bulk, and group them per user.
3. **[minor]** app/services/users.py:1119 (`grant_view`) / api/schemas.py:599 (`GrantOut`) — rule 1.2: if a grant points to a region or branch that no longer exists, `load_principal` correctly ignores it (fails closed). The admin API, however, still lists it with `scope_type="region"` and `scope_code=null`. The admin sees an apparently valid grant that gives nothing, and nothing says it is broken. Fix: return a flag such as `orphaned: bool` (or a non-null `scope_code` placeholder) so the UI can show it and the admin can revoke it.
4. **[nit]** api/schemas.py:633 / app/services/users.py:1144 — rule 1.1: email is only checked for `"@"`, so `UserCreate.email` accepts values like `"a@"` or `"@x"`. A mistyped pre-registration creates a user that will never link, because linking needs an exact verified-email match. Fix: use `pydantic.EmailStr` (needs `email-validator`) or a stricter regex. Keep the Arabic `detail` for the 422.
5. **[nit]** tests/test_auth_api.py:59 onward (e.g. `api_client, world, path`) — rule 7.1: test functions now declare `-> None`, but their fixture parameters are still untyped. Fix: annotate them (`api_client: TestClient`, `world: dict[str, Any]`, `session: Session`, …) for consistency with the rule.

### Notes
- Round 1 findings 1–7 are all fixed in this diff:
  - `/regions` follows `region_scope`.
  - Grants pointing to a missing region or branch fail closed, and the lookup filters by tenant.
  - The `create_admin` query filters by tenant.
  - Test dates are pinned.
  - Types are added.
  - The last-admin guard only counts other active admins.
  - The cascade on `User.roles` is gone.
- This PR touches Keycloak JWT verification, Casbin, `user_roles` and the admin role endpoints, so the Codex review is still **mandatory** after 2026-12-22 (it is already tracked in AGENTS.md).
- I could not confirm locally that `openapi.json` is up to date: running `is_up_to_date()` needs approval. CI's export check covers it.
- Token verification looks right:
  - RS256 only, with required `exp/iat/iss/aud/sub`.
  - ID and refresh tokens are rejected by `typ`.
  - A JWKS outage returns 503.
  - The realm import (`infra/keycloak/import/deraah-realm.json`) sets the `balady-api` audience mapper and `registrationAllowed: false`, so linking a user by verified email is safe for now.
- Linking an account by verified email is the trust boundary. If Keycloak ever adds self-registration, social/IdP brokering or AD without enforced email verification, review `sync_login` again before turning it on.

## Round 3

_Reviewer: claude (fallback: Codex usage limit) - main...a16cfd0 on 2026-12-06 08:55._

### Verdict
`approve with nits`

### Findings
1. **[minor]** tests/test_users_access.py:313 — rule 8.1: `test_parallel_first_login_reuses_the_winner` does not test the code it claims to test. After `_miss_once`, the second `sync_login` goes to `_link_or_create`. Its email lookup finds the winner's row, whose `keycloak_sub` already equals `sub`, so the user is returned at once from the link path. The `begin_nested()` savepoint and the `except IntegrityError` re-read in `app/services/users.py` (`_link_or_create`, create branch) never run, so that recovery path has no test, and the comment "insert collides -> re-read" is wrong. Fix: make the email lookup miss as well, for example by monkeypatching the `User` email query, or by having the winner insert with a different email casing that only the unique index catches. Alternatively, call the create branch directly after committing a row with the same `sub`. Then assert there is no 500, one user, and one `user.first_login` row.
2. **[minor]** app/services/users.py:1207–1212 (`grant_role`) / alembic/versions/0005_users_roles_audit.py:96 — rule 1.2: duplicate grants are blocked only by a check-then-insert. `user_roles` has no unique constraint, so two concurrent `POST /admin/users/{id}/roles` with the same body both pass `count()` and insert two identical grants, each with its own audit row. Revoking one leaves the other in place without the admin noticing. A plain `UNIQUE(tenant_id, user_id, role_id, scope_type, scope_id)` does not work, because `scope_id` is NULL for global grants. Fix: add two partial unique indexes, one `WHERE scope_id IS NULL` on `(tenant_id, user_id, role_id)` and one `WHERE scope_id IS NOT NULL` on `(tenant_id, user_id, role_id, scope_type, scope_id)`. Both SQLite and Postgres support them. Put them in the model and the migration, and map the `IntegrityError` to the existing `conflict` error.
3. **[minor]** app/services/users.py:1232–1242 (`revoke_role`) — rule 1.1: the last-admin guard reads the other admins without a lock. If two admins revoke each other's global `admin` grant at the same time under Postgres READ COMMITTED, each request still sees the other admin and both succeed, leaving the tenant with no admin. `create-admin` can recover from this, so the impact is limited. Fix: before counting, lock the tenant's global admin grants (`SELECT … FOR UPDATE` on the `user_roles` rows joined to `roles.key='admin'`), or take a per-tenant advisory lock (`pg_advisory_xact_lock`).
4. **[nit]** app/services/access.py:922–940 (`_grant` / `load_principal`) — rule 2.1: every authenticated request runs one `scope_target` query per non-global grant, plus one `Branch` query per region grant. That is N+1 on the hot path. `users_with_grants` already shows how to do this in bulk. Fix: load the tenant's region and branch ids and codes for the user's grants in two queries, then build the `Grant`s in memory.
5. **[nit]** tests/test_users_access.py:73–176, 313, 324 — rule 7.1: test functions still have untyped fixture parameters (`session`, `org`, `monkeypatch`, the parametrized `role, scope_type, code, kind`). Round 2's finding 5 was fixed in `test_auth_api.py` but not here. Fix: annotate them, e.g. `session: Session`, `org: dict[str, Any]`, `monkeypatch: pytest.MonkeyPatch`, `role: str`.
6. **[nit]** api/schemas.py:640–644 (`GrantCreate`) — rule 3.7: `role` and `scope_code` have no length limit. They are only used in parameterized queries and Arabic error messages, so they are safe, but an arbitrarily long string gets echoed back in `detail`. Fix: add `Field(max_length=64)`, which matches `roles.key` and the code columns.

### Notes
- Round 2's findings 1–4 are fixed: the first-login race uses a savepoint and a conditional UPDATE, the admin user list loads grants in bulk and filters by tenant, orphaned grants are flagged, and emails are checked with a regex. Finding 1 above is about test coverage of that fix, not the fix itself.
- `PyJWKClient` fetches the JWKS again whenever a token has an unknown `kid`. Anyone without credentials can therefore make the API call Keycloak once per request by sending random `kid`s. This is acceptable for P1, but consider rate-limiting refetches (for example, at most one per N seconds) before production.
- This PR touches Keycloak JWT verification, Casbin, `user_roles` and the admin role endpoints. A Codex review is **mandatory** after 2026-12-22, and it is already tracked in AGENTS.md.
- I did not regenerate or diff `openapi.json`. CI's export check covers it.
- This is the third claude round on this branch (review plus two fix rounds), so AGENTS.md allows no more rounds. Any remaining findings should go under "Remaining review findings" in the PR.
