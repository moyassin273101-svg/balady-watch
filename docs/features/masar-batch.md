# Masar batch robots (work claims and per-item results)

| | |
|---|---|
| Status | backend only; no registered template uses the Masar steps until PR 4 (renewal v4) |
| Last updated | 2026-12-21, `feat/backend-masar-replies` (renewal v4 PR 3b: `masar_read_reply`, mock robot, claim fixes) |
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
| `tasks` (`batch_claim_*`, `batch_client_id` (0026), `batch_attempts`, state, outcome) | write | same | in the above |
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
work id → unknown, the same answer as a missing one, nothing touched; a request_key reused
by another client or action returns nothing of theirs; `done` with no saved branch name and
a missing or < 0.9 score → invalid; the robot button's 409; user session 401.
`tests/test_masar_replies.py`: recorded (closure yes / no, reply on the request, naive UTC);
no_reply → acknowledged, lease released, no attempt; already_recorded and conflict (first
stays, alert, audit denied); late reply on a closed case → stored, case_closed, nothing
reopened; unknown for another tenant's work id, another case's number or a missing work id
(audited denied, no detail); invalid for a Hijri, offset-less or date-only `replied_at`,
reply_text > 2000, bad closure, no work_id, expired lease; the engine branches on
`closure` / `no_closure`. `tests/test_masar_mock.py`: the mock robot end to end (ok,
uncertain, no_reply, closure). `tests/test_masar_claim_pg.py` (integration): two claims at
the same moment never share a work_id.

## 7. Security notes
- The tenant is always the robot client's; every lookup filters by it. An unknown work id or
  request number gets `unknown` with the same answer whether or not another tenant has it.
- Item fields are the agreed ones only (data minimisation); request numbers are validated.
- Each item is its own transaction; an unexpected error is logged with its trace and the item
  answers `invalid` with a generic Arabic detail.
- Work calls lock their candidate rows on Postgres (`FOR UPDATE SKIP LOCKED`); a held claim
  is returned only to the client and action that made it (`tasks.batch_client_id`).
- A reply names its work_id and that task's request number; any other pair is `unknown`.
- Codex round owed after 2026-12-22 (`docs/REVIEW_GATE.md`).

## 8. Limits
- Split (over 400 lines): PR 3a opening, PR 3b replies and the mock robot (done). **PR 3c** (`feat/backend-masar-setup`):
  the adapter and registry shape of §a (`template_versions`, `extra_accounts`, `RobotSpec.account_key`,
  registry by (kind, version)), `ensure_robot_setup` for Masar robots, the admin registry's
  new actions, and the licensing manager's confirm-branch action. Until then batch robots
  are seeded by hand (tests do).
- One Masar request per case; a duplicate in Masar after a lost report is handled by hand
  (design "Known limits").
