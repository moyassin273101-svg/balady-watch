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
