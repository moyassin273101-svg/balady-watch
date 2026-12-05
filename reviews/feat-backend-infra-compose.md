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

## Round 2

_Reviewer: claude (fallback: Codex usage limit) - main...66f04b1 on 2026-12-05 18:59._

I couldn't run a test of PowerShell 5.1 here, so finding 1 is based on how 5.1 is known to behave rather than a test run. Here is the review.

### Verdict
`changes requested`

### Findings
1. **[major]** scripts/infra.ps1:65 (`& docker volume inspect balady-watch_postgres-data *> $null`) — rule 1.1: this probably breaks the first `up` on a fresh clone. The documented command is `powershell -File scripts/infra.ps1 up`, which runs Windows PowerShell 5.1, and the script sets `$ErrorActionPreference = "Stop"`. In 5.1, when you redirect a native command's stderr (`*>` includes `2>`), each stderr line becomes an error record. With Stop set, that ends the script. On a fresh clone the volume doesn't exist, so `docker volume inspect` writes "Error: No such volume" to stderr. This code also only runs when DB secrets are being generated, which is exactly the first run. So `up` would likely stop with a NativeCommandError before it writes `.env`. CI runs the script under `pwsh` (7.x), which doesn't have this behaviour, so the CI `infra` job won't catch it. I couldn't run 5.1 in this session to confirm. Fix: don't redirect stderr while Stop is in effect. For example, set `$ErrorActionPreference = "Continue"` just around that call, or check `(& docker volume ls -q --filter name=^balady-watch_postgres-data$)` instead, which writes nothing to stderr. Then run `powershell -File scripts/infra.ps1 up` on a clean machine with 5.1.
2. **[minor]** scripts/infra.ps1:84 (`docker compose ps -a --format json | ForEach-Object { $_ | ConvertFrom-Json }`) — rule 1.1: this parsing assumes Compose prints one JSON object per line, which Compose ≥ 2.21 does. Older Compose prints a single JSON array. Windows PowerShell 5.1's `ConvertFrom-Json` doesn't unpack that array, so `$r.Service`/`$r.State` would be empty. Every service would then count as pending and `up` would time out after 300 s with a misleading message. Fix: wrap the output (`@(... | ConvertFrom-Json)`) and flatten nested arrays, or require a minimum Docker Compose version in the README.
3. **[nit]** infra/postgres/init/01-databases.sh:8,11 — rule 3.2 / 3.7: `KEYCLOAK_DB_PASSWORD`/`TEMPORAL_DB_PASSWORD` go into the SQL string as `'${...}'`. Generated secrets are letters and digits only, so this is safe by default. A hand-set password containing `'` would break the init script, and the error would show the start of the password in the logs. Fix: pass the passwords as psql variables and use `:'kc_pw'`, or document that passwords must be letters and digits only in `.env.example`.
4. **[nit]** infra/temporal/setup-schema.sh:22 — rule 1.2: the first `update-schema` call sends its stderr to `/dev/null`. If it fails for any reason other than "no versioning yet" (a failed migration, a wrong password), the script falls through to `setup-schema -v 0.0`, and that error is what you see. The real cause is lost. Fix: save the first error to a variable, and print it if the fallback also fails.

### Notes
- All round-1 findings are fixed. The smoke test now ignores Keycloak's built-in roles, refuses to generate DB passwords when the Postgres volume already exists, and checks every DB role login. The schema password now comes from `SQL_PASSWORD`, and the compose header comment matches the script.
- DESIGN.md §7, §8, §9 (`minio_key`) and the P1 exit criterion in §11 still say MinIO, while the code uses SeaweedFS. DECISIONS.md records this as pending owner approval. List it under "Requests to other owners" or open questions in the PR.
- The Temporal healthcheck uses `nc -z` inside `temporalio/server:1.32.2`. The image's `nc` should be confirmed, since otherwise the service never becomes healthy. If CI's `infra` job passes, that confirms it.
- This branch also carries the design amendment (commit `e57cd30`, identity-only Keycloak, tenancy, assets). Point it out in the PR description so the owner reviews the DESIGN.md text on its own.
- The PR adds no auth code, Casbin, `user_roles` or token handling; the realm import only defines demo identities and clients. A Codex review after 2026-12-22 is optional, not mandatory.

## Round 3

_Reviewer: claude (fallback: Codex usage limit) - main...b003c34 on 2026-12-05 19:02._

### Verdict
`approve with nits`

### Findings
1. **[nit]** infra/postgres/init/01-databases.sh:8 — rule 1.1: the `psql` line has a run of spaces in the middle (`--dbname "$POSTGRES_DB"      -v kc_pw=...`). This looks like a leftover line join from the round-2 fix. It works, but it makes the line hard to read and diff. Fix: split it into a proper `\` continuation, one option group per line.
2. **[nit]** infra/temporal/setup-schema.sh:4-5,21-24 — rule 1.2: the header says `setup-schema -v 0.0` "is skipped once versioning exists". That only holds when the first `update-schema` succeeds. If it fails on an already-initialised DB for some other reason, such as a transient connection error, the fallback runs `setup-schema -v 0.0` against existing schema tables. Today the round-2 fix surfaces the original error, so this is a misleading comment rather than a bug. Fix: reword the comment to say the fallback is for an empty DB only. Optionally, check for `schema_version` with a `psql`/`temporal-sql-tool` query before falling back.

### Notes
- All round-2 findings are fixed:
  - The volume probe now uses `docker volume ls --filter`, which writes nothing to stderr, so it is safe on PowerShell 5.1.
  - The `compose ps` JSON is flattened for both the per-line and the array output formats.
  - The DB passwords go to `psql` as `:'var'` variables.
  - The first Temporal schema error is kept when the fallback fails.
- The fixes for PowerShell 5.1 can't be tested in CI, because the `infra` job uses `pwsh`. Before opening the PR, run `powershell -File scripts/infra.ps1 up` once from a clean clone with no `.env` and no volumes, and say in the PR that you did.
- DESIGN.md §7 (the diagram line next to the edited Keycloak line), §8, §9 (`minio_key`) and §11 still say MinIO. Per DECISIONS.md, the change to SeaweedFS is waiting for owner approval. List it under "Requests to other owners" or open questions in the PR.
- The branch commits are authored as `your-email@example.com` (a placeholder git `user.email`). Not a checklist rule, but set a real author identity before the owner merges.
- The PR adds no auth code, Casbin, `user_roles` or token handling; the realm import only defines demo identities and clients. A Codex review after 2026-12-22 is optional, not mandatory.
