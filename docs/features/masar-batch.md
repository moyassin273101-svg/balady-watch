# Masar batch robots (work claims and per-item results)

| | |
|---|---|
| Status | backend only; no registered template uses the Masar steps until PR 4 (renewal v4) |
| Last updated | 2026-12-21, `feat/backend-masar-setup` (renewal v4 PR 3c: confirm-branch action, portal accounts list, robot/portal check) |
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
| licensing manager | `tasks:complete` (+ `complete_escalated`), branch scope | timeline, alerts | confirms the branch name in Masar after BRANCH_MATCH_UNCERTAIN; handles 3 failures, conflicts |
| admin | `robots:manage` | portal accounts (key, portal, name) | picks the account of a robot from a list |
| users | — | — | 401 on the batch routes; the robot button refuses batch steps (409) |

## 3. API endpoints
| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `POST /api/v1/rpa/batch/{action}/work` | robot client token | `BatchWorkIn` (limit 1–200, request_key ≤ 64) | `BatchWorkOut` | lease; same key = same claim |
| `POST /api/v1/rpa/batch/{action}/results` | robot client token | `BatchResultsIn` (claim_id, contract_version, ≤ 100 items) | `BatchResultsOut` (one verdict per item) | 409 on a contract mismatch |
| `POST /api/v1/tasks/{task_id}/masar-branch` | `tasks:complete`, branch scope, own or escalated task | `MasarBranchConfirm` (name ≤ 200 after trimming) | `TaskOut` | 404 out of scope / other tenant, 403 not the caller's, 409 not an escalated Masar open task whose last escalation was `BRANCH_MATCH_UNCERTAIN` (or a request already opened), 422 bad name; the task returns to the robot (`pending`, attempts reset) |
| `GET /api/v1/admin/portal-accounts` | `robots:manage` (tenant-wide) | — | `PortalAccountItem[]` (key, portal, display_name_ar) | never the credential asset or the people |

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
| `branches.masar_branch_name` | write | same; the confirm action: the user's branch scope | `branch.masar_name` (robot client or the confirming user) |
| `alerts`, `agent_steps` (timeline), `case_events` | write | same | — |

## 5. UI states
None yet (PR 5, web). The robot button answers 409 «ينفذ هذه الخطوة روبوت الدفعة اليومية».

## 6. Tests
`tests/test_masar_setup.py` (PR 3c): the manager confirms the name → branch name stored and
audited, task back to the robot, next work item carries it; empty / long name 422; not
waiting (pending, or request opened) 409; someone else 403; another tenant 404; portal
accounts list without credentials, this tenant only, 403 for a non-admin; a robot on a step
of another portal 422 on create and on activation (the right portal: 201 / 200); batch
robots and failed batch runs in the robot list and diagnostics (were a 500); both
`ROBOT_ACTIONS` lists match.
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
- Split (over 400 lines): PR 3a opening, PR 3b replies and the mock robot, PR 3c the
  confirm-branch action, the portal accounts list and the robot/portal check (done).
  **PR 3d** (`feat/backend-masar-adapter`, done): the adapter and registry shape of §a
  (`template_versions`, `extra_accounts`, `RobotSpec.account_key` and `mode`, registry by
  (kind, version)) and `ensure_robot_setup` for robots on an extra account (seeded only once
  the tenant has it); tests `tests/test_portal_versions.py`. The Balady adapter declares no
  Masar account or robot until template v4 (PR 4), so batch robots are still added by hand.
  Also in 3d: confirm-branch answers 409 unless the task's last escalation was
  `BRANCH_MATCH_UNCERTAIN` (not three failures such as `REQUEST_NO_NOT_READ`,
  `RETRY_NEEDS_CHECK` or lapsed leases): the code is kept in the task's `check_result`.
- One Masar request per case; a duplicate in Masar after a lost report is handled by hand
  (design "Known limits").
