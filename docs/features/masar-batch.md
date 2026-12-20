# Masar batch robots (work claims and per-item results)

| | |
|---|---|
| Status | backend only; no registered template uses the Masar steps until PR 4 (renewal v4) |
| Last updated | 2026-12-20, `feat/backend-masar-batch` (renewal v4 PR 3a: `masar_open_request`) |
| Owners | backend: Claude Code backend session · web: — |
| Design | `docs/features/renewal-v4-design.md` §c, §d, §j.1–4; contract `docs/rpa/MASAR_ROBOT_CONTRACT.md` v1 |

## 1. Purpose and user story
The two daily Masar robots run once a day over many licenses: they **pull** their work
(a lease on the waiting tasks) and **report per item**. The first opens a Masar request per
license and returns its number; the second reads the evictions officer's answer. Every item
gets its own verdict, so one bad item never spoils the batch.

## 2. Roles
| Role | Permissions used | Sees | May do |
|---|---|---|---|
| robot client (token, `robot-clients.md`) | its `actions` | the items of its tenant and action | claim, report |
| licensing manager | — (gets escalated tasks and alerts) | timeline, alerts | handles BRANCH_MATCH_UNCERTAIN, 3 failures, conflicts |
| users | — | — | 401 on the batch routes; the robot button refuses batch steps (409) |

## 3. API endpoints
| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `POST /api/v1/rpa/batch/{action}/work` | robot client token | `BatchWorkIn` (limit 1–200, request_key ≤ 64) | `BatchWorkOut` | lease; same key = same claim |
| `POST /api/v1/rpa/batch/{action}/results` | robot client token | `BatchResultsIn` (claim_id, contract_version, ≤ 100 items) | `BatchResultsOut` (one verdict per item) | 409 on a contract mismatch |

| Status | When | `detail` |
|---|---|---|
| 401 | no, unknown, revoked or expired robot token; a user session | `رمز الروبوت غير صالح أو منتهٍ أو ملغى` |
| 403 | the token lacks the action | `هذا الروبوت غير مسموح له بهذا الإجراء` |
| 404 | unknown action | |
| 409 | `contract_version` ≠ 1 | Arabic mismatch message; nothing stored |
| 422 | limit > 200, > 100 items, malformed body | |
| 429 | rate limit | |

## 4. Data touched
| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `masar_requests` (0025) | write | `tenant_id` of the robot client | `masar.request_opened`, `masar.reply`, `masar.reply_late`, conflicts |
| `tasks` (`batch_claim_*`, `batch_attempts`, state, outcome) | write | same | in the above |
| `robot_runs` (`mode = batch`, finished rows) | write | same | in the above |
| `branches.masar_branch_name` | write | same | `branch.masar_name` |
| `alerts`, `agent_steps` (timeline), `case_events` | write | same | — |

## 5. UI states
None yet (PR 5, web). The robot button answers 409 «ينفذ هذه الخطوة روبوت الدفعة اليومية».

## 6. Tests
`tests/test_masar_batch.py`: agreed item fields only; same request_key → same claim; limit
422; action not held → 403 (work and results); lapsed leases → attempt, 3 → licensing
manager; done → request + task done + run + branch name; repeat → already_recorded; other
number → conflict + alert; expired claim → invalid; one bad item among good ones;
BRANCH_MATCH_UNCERTAIN → escalated with candidates; contract mismatch 409; another tenant's
work id → unknown, the same answer as a missing one, nothing touched; reply routes 404 until
3b; the robot button's 409; user session 401.

## 7. Security notes
- The tenant is always the robot client's; every lookup filters by it. An unknown work id or
  request number gets `unknown` with the same answer whether or not another tenant has it.
- Item fields are the agreed ones only (data minimisation); request numbers are validated.
- Each item is its own transaction; an unexpected error is logged with its trace and the item
  answers `invalid` with a generic Arabic detail.
- Codex round owed after 2026-12-22 (`docs/REVIEW_GATE.md`).

## 8. Limits
- Split (over 400 lines): **PR 3b** (`feat/backend-masar-replies`): `masar_read_reply`
  results (recorded / acknowledged / already_recorded / conflict / case_closed / unknown, the
  late reply), its tests and the mock batch robot. **PR 3c** (`feat/backend-masar-setup`):
  the adapter and registry shape of §a (`template_versions`, `extra_accounts`, `RobotSpec.account_key`,
  registry by (kind, version)), `ensure_robot_setup` for Masar robots, the admin registry's
  new actions, and the licensing manager's confirm-branch action. Until then batch robots
  are seeded by hand (tests do).
- One Masar request per case; a duplicate in Masar after a lost report is handled by hand
  (design "Known limits").
