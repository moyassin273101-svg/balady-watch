---
name: audit
description: What must be written to audit_log and how - any new or changed sensitive operation or POST/PUT/PATCH/DELETE route (who, what, outcome, request id), refused attempts, the CHANGING_ROUTES test and the coverage table in docs/AUDIT.md.
---

# Audit log (rule 10)

Reference and the coverage table: `docs/AUDIT.md`. Code: `app/services/audit.py`,
`api/audit_denied.py`.

## What must be recorded
Every sensitive operation writes **one row in the same transaction as the change**:
- cases (open, close), tasks and approvals (complete, approve, reject, hand-off decisions),
  email link use;
- robot runs (start, launch, cancel, result, abandon, timeout);
- documents (upload; download when it exists), licenses and imports (create, update);
- users, role grants and revokes, robot registry, portal account people, demo data;
- a signed-in user's refused attempt (403): `access.denied`, outcome `denied`.

A read is not audited. An out-of-scope 404 is deliberately not audited (it must look like a
missing object).

## A row
`audit.record(...)` fills: `actor` / `actor_user_id` (the user, or `cli`, `system`, `robot`,
`agent`), `action` (`entity.verb`, e.g. `task.approve`), `entity`, `entity_id`, `before` /
`after` (the values that changed and the context), `tenant_id`, `at` (UTC), `outcome`
(`success`, `denied`, `failed`) and `request_id` (taken from the request's log fields).

## Adding or changing an operation
1. Call `audit.record()` in the service, inside the transaction of the change (not in the
   route, not after the commit).
2. A new POST/PUT/PATCH/DELETE route: add it to `CHANGING_ROUTES` in
   `tests/test_audit_api.py` with its action (the test fails until it is audited or listed
   as exempt with the reason).
3. Add the row to the coverage table in `docs/AUDIT.md`, and a test that the row is written
   (`tests/test_audit_coverage.py` or the feature's own test).
4. Role, permission and assignment changes go through `app/services/users.py`, which audits.
5. Name the audit actions in the feature's `docs/features/<feature>.md` (skill
   `feature-handoff`).

## Never
- A token, a password, a file's content or a presigned URL in `before`/`after`.
- UPDATE, DELETE or TRUNCATE on `audit_log` (database triggers refuse them); a migration may
  only ADD COLUMN.
- An audit row written in a separate transaction "best effort", or skipped on the failure
  path: a failed operation is a row with outcome `failed`.
- The user's email in a log line because "it is in the audit row anyway" (skill
  `logging-request-id`).
