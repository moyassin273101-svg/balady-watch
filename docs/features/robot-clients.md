# Robot clients (batch robot tokens)

| | |
|---|---|
| Status | backend only (no web screen yet; admins use the API or the CLI) |
| Last updated | 2026-12-20, `feat/backend-robot-clients` (renewal v4 PR 2) |
| Owners | backend: Claude Code backend session · web: — |
| Design | `docs/features/renewal-v4-design.md` §c, §g |

## 1. Purpose and user story
The daily Masar batch robot (PR 3) is not a user and has no Keycloak session. An admin issues
it a **robot client**: a token that reaches only `/api/v1/rpa/batch/{action}/...` for the
actions listed on it, in one tenant, for at most a year. The token is shown once (stored in the
Orchestrator credential asset); only its SHA-256 is kept. Admins rotate or revoke it.

## 2. Roles
| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| admin (global grant) | `robots:manage` | the tenant's robot clients (never tokens) | create, rotate, revoke |
| robot client (token) | none in Casbin; its `actions` column | its own check | call `/rpa/batch/{its action}/...` |
| any other role | — | — | 403 on the admin routes |

## 3. API endpoints
| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/robot-clients` | `require_global(robots, manage)` | — | `RobotClientOut[]` | no token |
| `POST /api/v1/admin/robot-clients` | same | `RobotClientCreate` (key, display_name_ar, actions ≥ 1, days ≤ 365) | `RobotClientIssued` 201 | token once, `Cache-Control: no-store` |
| `POST /api/v1/admin/robot-clients/{key}/rotate` | same | `RobotClientRotate` (days) | `RobotClientIssued` | old token stops at once |
| `POST /api/v1/admin/robot-clients/{key}/revoke` | same | — | `RobotClientOut` | for good |
| `GET /api/v1/rpa/batch/{action}/check` | robot client token (`api/batch.py`) | `Authorization: Bearer bwr_...` | `BatchCheckOut` | the work/results routes come in PR 3 |

| Status | When | `detail` |
|---|---|---|
| 401 | batch: no, unknown, revoked or expired token, or a user's Keycloak token; user routes: a `bwr_` token | `رمز الروبوت غير صالح أو منتهٍ أو ملغى` / the usual sign-in message |
| 403 | the client does not hold the action; admin routes without `robots:manage` | `هذا الروبوت غير مسموح له بهذا الإجراء` |
| 404 | unknown action; a client of another tenant | |
| 409 | key taken; rotate/revoke a revoked client | |
| 422 | bad key, empty name, no action, unknown action, days outside 1–365 | |
| 429 | over `RATE_LIMIT_ROBOT_BATCH` (30/min per client) or the anonymous limit per address | |

## 4. Data touched
| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `robot_clients` (migration 0024) | write | `tenant_id` from the admin, or from the token's row | `robot_client.create/rotate/revoke`; `robot_client.refused` (denied) |

## 5. UI states
None yet (web follows when the owner asks). CLI: `robot-client-create KEY --name --action ... [--days]`,
`robot-client-rotate KEY`, `robot-client-revoke KEY`, `robot-client-list`.

## 6. Tests
`tests/test_robot_clients.py`: token shown once and hashed; bad input; taken key; non-admin
403; valid token; no token; wrong token; revoked; expired; action not held; unknown action;
rotation; user session on a batch route; robot token on user routes; other tenant; token never
logged; rate limit; CLI. Route guard and audit coverage lists in `tests/authz_routes.py` and
`tests/test_audit_api.py`.

## 7. Security notes
- Token = `bwr_` + 32 random bytes (`secrets`); only SHA-256 stored; never in logs, audit rows
  or list responses. The `bwr_` prefix lets `verified_claims` refuse it before Keycloak.
- The tenant comes from the client's row, never from the request.
- Refusals of a known client are audited; unknown tokens are only logged (no token text) and
  counted against the client address.
- Codex round owed after 2026-12-22 (`docs/REVIEW_GATE.md`).

## 8. Limits
- No web screen; no un-revoke (create a new client).
- `last_used_at` is written on every call (one row update per call, ≤ 30/min).
