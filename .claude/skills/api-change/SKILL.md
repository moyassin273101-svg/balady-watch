---
name: api-change
description: Add or change an API endpoint, request or response schema - /api/v1 additive-only rules, route guards and branch scope, 404 for out-of-scope, Arabic errors, audit, rate limits, and regenerating openapi.json and the generated web types and schemas in the same PR.
---

# API change

`openapi.json` at the repo root is the contract between the backend and `web/`. The frontend
session consumes it (generated types), never edits it and never mocks an endpoint that
contradicts it; a missing endpoint is requested from the backend. Contract text:
`docs/API_CONTRACT_P2.md`.

## Versioning (`api/versioning.py`)
- Every router is mounted under `/api/v1`. The old unversioned path is a hidden, deprecated
  alias (`Deprecation: true`, `Link: ...; rel="successor-version"`); aliases are removed only
  with the owner's approval. Robot callbacks answer at `/rpa/...` and `/api/v1/rpa/...`.
- **v1 is additive only** (one exception, see below): a new endpoint, a new optional
  request field, a new response field, a new enum value the client tolerates. Removing or renaming a field or endpoint,
  making an optional field required, changing a type or what a status code means is
  **breaking** and is called out in the PR.
- **A breaking change never lands in one PR** (owner decision 2026-12-14): expand–contract
  under `/api/v1`, three PRs:
  1. **Backend, expand:** add the new shape (field, endpoint, value) and keep the old one
     working, marked deprecated in `openapi.json` (`deprecated=True`). Regenerated web types
     still compile: the required check `Web (lint + build)` stays green.
  2. **Frontend, migrate:** `web/` moves to the new shape.
  3. **Backend, contract:** a later PR removes the old shape, only when all the conditions
     of the exception below hold (step 2 merged, no robot caller, one release passed).
  A PR that turns the required check `Web (lint + build)` red is not merged: if regenerated
  types break the web build, the change was not additive; go back to step 1.
- **The one exception to "additive only" is step 3**, and only when all of this holds:
  the old shape is marked deprecated in `openapi.json` (step 1 is merged); no caller is
  left in `web/` (step 2 is merged); no robot uses it: if the shape is part of the robot
  contract, the removal PR bumps `ROBOT_CONTRACT_VERSION` (`orchestrator/contract.py`,
  `docs/rpa/BALADY_ROBOT_CONTRACT.md` §0) and the deployed UiPath robots are upgraded to
  that version first (a robot on the old version fails with `ROBOT_CONTRACT_MISMATCH`;
  the mock robot proves nothing about them); and at least one release has passed since
  it was deprecated. The removal PR says so and names the three PRs. Anything else that
  removes or changes a shape is refused.

## Every route
1. **Guard:** `require(resource, action)` / `require_global(...)` (or `get_principal`, then
   it narrows its data itself). Never trust roles from the Keycloak token. A new resource or
   action goes into `app/authz.py` POLICY with tests.
2. **Scope:** narrow queries with `principal.branch_scope(...)` and `tenant_id`. An object of
   another branch or tenant answers **404** with the same Arabic message as a missing one;
   403 means the role lacks the action.
3. **Input:** Pydantic models with limits (`DbId`, `max_length`, `extra="forbid"` where it
   fits); uploads checked by content and size.
4. **Output:** an explicit `response_model` in `api/schemas*.py` (files at the size limit:
   add a new schema file). Datetimes use `UtcDateTime`.
5. **Errors:** `detail` in Modern Standard Arabic; document 401/403/404/422/429 (every
   operation documents the 429 with `Retry-After`). No trace, path or SQL in a response.
   A 409 or 410 a screen branches on also carries a stable `code` (`api/errors.py`
   `ERROR_CODES`, raised through `refusal()`): add the code there, never rename one.
6. **Thin layer:** the route calls a service in `app/services/`; no business logic in `api/`.
7. **Changing routes (POST/PUT/PATCH/DELETE):** audit them (skill `audit`). A change the live
   panel shows calls `events.emit()` in the same transaction, ids only.
8. **Rate limits** stay on (`api/ratelimit.py`); expensive or anonymous routes get a stricter
   one.

## Before the PR
```powershell
python cli.py export-openapi          # regenerate openapi.json; CI fails if it is stale
pytest tests/test_route_guards.py tests/test_authz_matrix.py tests/test_authz_scope.py tests/test_audit_api.py -q
```
- The route walk covers a new route automatically; a route that only `get_principal` guards
  gets its own scope test.
- A list, search or dashboard endpoint: k6 before and after (skill `mcp-workflow`).
- **Regenerate the web outputs in the same PR** (owner decision 2026-12-14), whenever
  `openapi.json` changed:
  ```powershell
  cd web; pnpm install --frozen-lockfile; pnpm run gen:api; pnpm run --if-present gen:zod
  ```
  Commit the two generated outputs, `web/src/types/api.d.ts` and
  `web/src/schemas/generated/*.gen.ts`. They are the **only** `web/` files the backend may
  change: never fix a screen, a test or a hand-written schema there; if the new types break
  the web build, say so under "Requests to other owners". A script that `web/package.json`
  on `main` does not have yet (e.g. `gen:zod` before its PR merges) does not apply: say so
  in the PR, and never write a `*.gen.ts` by hand. Regenerate on a branch that holds the
  latest `main`: the frontend session also regenerates these files.
- Tick "API contract" in the PR template and name the new endpoints and schemas for the
  frontend session under "Requests to other owners".
- A feature PR documents its endpoints in `docs/features/<feature>.md` (skill
  `feature-handoff`).
