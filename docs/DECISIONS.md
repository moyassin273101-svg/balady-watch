# Decisions log

One line per decision that changes or clarifies `docs/DESIGN.md`. Newest last.

| Date | Decision | Reason |
|---|---|---|
| 2026-12-05 | DESIGN §7: Keycloak = identity only (SSO/MFA/AD); roles, user scope, `assignment_rules`, `delegations` live in the platform DB, enforced with Casbin. §9: `tenant_id` on every table (single tenant `deraah`), `renewal_jobs` moved to `legacy_renewal_jobs` (never deleted), `licenses` → `assets` with `kind` and a `License` alias. | Admins must change roles and assignees from the platform UI without entering Keycloak; locked P1 decisions (see `AGENTS.md`) had to be reflected in the approved design. |
| 2026-12-05 | Document storage in Docker Compose uses **SeaweedFS** (S3 API) instead of MinIO; the code talks to S3 only (boto3). Owner approved (2026-12-05); DESIGN §7/§8/§9/§11 updated (`minio_key` → `s3_key`). | The `minio/minio` image was removed from Docker Hub (404, not pullable); SeaweedFS is Apache-2.0 (no AGPL concern for SaaS) and mature. |
