# Review: feat/backend-infra-compose

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...2b06533 on 2026-12-05 18:51._

### Verdict
`changes requested`

### Findings
1. **[major]** scripts/smoke_infra.py:77 together with infra/keycloak/import/deraah-realm.json:1 — rule 1.1: the Keycloak smoke check fails whenever the access token has any `realm_access.roles`. The realm import doesn't override Keycloak's defaults. By default every user gets the composite `default-roles-deraah` (which includes `offline_access` and `uma_authorization`), and the built-in `roles` client scope copies those roles into `realm_access.roles` in the access token. So the token will almost certainly carry realm roles, and `smoke` (and the new CI `infra` job) will fail with "token carries realm roles". If it passed locally, say so in the PR. Fix: either strip realm roles from tokens in the realm (remove the `roles` scope from the `balady-web`/`balady-dev` clients' default scopes, or set the realm-roles mapper's `access.token.claim` to false), or make the check ignore Keycloak's built-in default roles and fail only on roles we define.
2. **[minor]** infra/postgres/init/01-databases.sh:1 with scripts/infra.ps1:42 — rule 1.2: the Keycloak and Temporal role passwords are set only on the first start of an empty Postgres volume. If `.env` is lost or a value is cleared, `infra.ps1 up` quietly generates new secrets that no longer match the volume. Keycloak and Temporal then fail authentication, and the only symptom is a generic "did not become healthy". Fix: when `Initialize-EnvFile` generates a DB password while the `postgres-data` volume already exists, print a warning (or refuse and point to `infra.ps1 reset`).
3. **[minor]** scripts/smoke_infra.py:39-53 — rule 1.1: the docstring says the keycloak/temporal databases "accept logins", but only the `keycloak` role's login is tested. The `temporal` role/password is never checked here. Fix: also connect to the `temporal` database as `temporal` with `TEMPORAL_DB_PASSWORD`, or reword the docstring.
4. **[nit]** infra/temporal/setup-schema.sh:8 — rule 3.2: `--pw ${POSTGRES_PWD}` puts the DB password on the process command line, where `ps` in the container shows it. That's acceptable for local dev. Fix: if this ever moves past local dev, use `SQL_PASSWORD` from the environment instead of the CLI flag.
5. **[nit]** git log `e57cd30` — rule 7.5: the design amendment (identity-only Keycloak, tenancy, assets, legacy jobs) is a separate decision from the compose infra but ships on `feat/backend-infra-compose`. Each commit is still a single logical change, so this is only about PR scope. Fix: mention it clearly in the PR description so the owner reviews the DESIGN.md text change on its own.

### Notes
- DESIGN.md §7, §8, §9 (`minio_key`) and §11 still say MinIO, and CLAUDE.md says "mock … MinIO". DECISIONS.md says the switch to SeaweedFS is pending owner approval. Put this under "Requests to other owners" or open questions in the PR so it isn't lost.
- `KC_HOSTNAME: http://localhost:8180` makes the token issuer `http://localhost:8180/realms/deraah`. When the API later runs inside the compose network, it has to validate against that issuer even though it reaches Keycloak at `keycloak:8080`. Plan for this in the auth PR.
- The `balady-dev` password-grant client is clearly marked as local-only. Make sure a future prod realm export doesn't copy it.
- The compose file's header comment (line 3) still suggests `up -d --wait`, which `infra.ps1` deliberately avoids because of the one-shot init jobs. Align the comment with the script.
- This PR doesn't touch auth code, Casbin or tokens, so a Codex review after 2026-12-22 is optional, not mandatory.
