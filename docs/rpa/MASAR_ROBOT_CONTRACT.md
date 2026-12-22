# Masar batch robot contract — version 1

The contract between the platform and the two daily Masar robots (UiPath, attended):
**`masar_open_request`** opens a "طلب سداد مدفوعات حكومية" request per license and
**`masar_read_reply`** reads the evictions officer's answer. Design:
`docs/features/renewal-v4-design.md` §c, §d, §j. Code: `api/batch.py`,
`app/services/masar_work.py`, `masar_results.py`, `masar_replies.py`; mock robot
`orchestrator/mock_batch.py`.

**Status:** both actions are live: `masar_open_request` (PR 3a) and `masar_read_reply` with
the mock robot of §7 (PR 3b). This file is the agreed v1. A `done` open result for a branch
with no saved Masar name needs `match_score` ≥ 0.9 (else `invalid`: report
`BRANCH_MATCH_UNCERTAIN`). The attended Balady robot has its own contract
(`BALADY_ROBOT_CONTRACT.md`).
Template v4 uses both actions on the `masar_main` account (PR 4a, per-tenant switch:
`docs/features/renewal-v4.md`).

## 1. Authentication
- `Authorization: Bearer <robot client token>` (`bwr_...`), issued by an admin
  (`robot-client-create` or `POST /api/v1/admin/robot-clients`), stored in an Orchestrator
  Credential asset. The token gives the tenant and the actions; nothing in the path or body
  names a tenant. Check it before the run: `GET /api/v1/rpa/batch/{action}/check`.
- No token, unknown, revoked or expired → 401. An action the token does not hold → 403.
  Another action name → 404. A user's Keycloak session is never accepted.
- Masar login: a Microsoft account from an Orchestrator Credential asset; no Nafath.
- Limits: 30 calls/min per robot client (`RATE_LIMIT_ROBOT_BATCH`), and per address.

## 2. Work: `POST /api/v1/rpa/batch/{action}/work`
Body: `{"limit": 50, "request_key": "<run id>"}` — `limit` 1–200 (default 50);
`request_key` ≤ 64, the robot's run id: a retry with the same key during the lease returns
the **same** `claim_id` and items and counts no attempt.

Answer:
```json
{"claim_id": "c_...", "claimed_until": "2026-12-21T06:00:00Z", "contract_version": "1",
 "items": [{"work_id": 812, "branch_name": "…", "branch_code": "RYD-003",
            "license_number": "…", "civil_defense_permit_no": null,
            "expiry_date": "2027-03-18", "masar_branch_name": null,
            "masar_request_no": null, "attempt": 1}]}
```
- Only these fields; `claim_id` is `null` when there is no work.
- The items are leased until `claimed_until` (`RPA_BATCH_CLAIM_HOURS`, default 4 h): no other
  call gets them. **Do not act on an item after `claimed_until`.**
- `masar_open_request`: `attempt` counts leases that ended without a result plus `failed`
  results. At 3 the task goes to the licensing manager and is no longer offered.
  **`attempt > 1`: first search Masar for an open request of this license and report its
  number instead of opening a new one.**
- `masar_read_reply`: each item has its `masar_request_no`; read only these requests in the
  inbox (renewals only). An item never reported is offered again the next day.

## 3. Results: `POST /api/v1/rpa/batch/{action}/results`
Report **each item right after it is handled**, not at the end of the run. Up to 100 items:
```json
{"claim_id": "c_...", "contract_version": "1", "robot_version": "2.0.0", "items": [...]}
```
`masar_open_request` items:
- `{"work_id": 812, "status": "done", "masar_request_no": "…", "masar_branch_name": "…",
  "match_score": 0.97}` — `masar_request_no`: letters, digits and `-`, ≤ 64.
  `masar_branch_name` (≤ 200) is stored on the branch the first time and sent back in later
  items.
- `{"work_id": 813, "status": "failed", "error_code": "LICENSE_NOT_FOUND",
  "error_message": "…"}` (code ≤ 32, message ≤ 500).
- **Branch choice:** with no `masar_branch_name` in the item and a best `match_score` below
  **0.9**, open **no** request; report `failed` with `error_code = BRANCH_MATCH_UNCERTAIN` and
  `candidates`: up to 5 `{"name": "…", "score": 0.8}` (each score below 0.9). The task goes
  to the licensing manager, who confirms the name; the item comes back with it.

`masar_read_reply` items (always with the `work_id` they were claimed with):
- `{"work_id": 905, "masar_request_no": "…", "status": "done", "closure": "yes" | "no",
  "reply_text": "…" (≤ 2000), "replied_at": "2026-12-22T09:15:00+03:00"}` — `replied_at`
  Gregorian ISO 8601 **with an offset**; a Hijri, partial or offset-less date is `invalid`.
  It may not be in the future or before the request was opened (5 minutes of clock skew
  allowed). A repeat with the same `closure` is `already_recorded`; another `closure` is a
  `conflict`.
- `{"work_id": 905, "masar_request_no": "…", "status": "no_reply"}` — no answer yet: the
  normal state for days, never a failure.

A `contract_version` other than `"1"` → **409** for the whole call, nothing stored.

## 4. Verdicts (HTTP 200, one per item, in order)
| verdict | meaning | robot does |
|---|---|---|
| `recorded` | stored | next item |
| `acknowledged` | `no_reply` noted, lease released | nothing |
| `already_recorded` | same item, same values (a repeat) | nothing |
| `conflict` | another value was recorded first; it stays, the licensing manager is alerted | stop on this item; a person checks Masar |
| `case_closed` | the case is no longer active (a late reply is still stored) | nothing |
| `unknown` | not a work item / request number of this tenant (reveals nothing else) | log it |
| `invalid` | refused with an Arabic `detail`, nothing stored (expired lease, bad number, bad date…) | fix; the item returns next run |

Each item is its own transaction: one bad item never drops the others.

## 5. What the platform writes per item
A `robot_runs` row written finished (`mode = batch`, no tokens), then: step 1 `done` → a
`masar_requests` row, the task done, a timeline line «فُتح طلب مسار رقم …»; step 2 `done` →
the reply on the request, the task done with outcome `closure` / `no_closure` (the engine
branches); `failed` → the reason on the timeline, the task stays open. Audit actions:
`docs/AUDIT.md` "Masar batch".

## 6. Rules for the robot
1. One run per action per day; a new `request_key` per run, the same key on a retry.
2. Report each item right after it; never after `claimed_until`.
3. `attempt > 1`: search Masar for an existing request first.
4. Never open a request with an uncertain branch (§3).
5. Never send fields beyond §3; never log the token.

## 7. Mock robot
`orchestrator/mock_batch.py` (`MockBatchRobot`, scenarios `ok`, `uncertain`, `no_reply`,
`closure`) follows this contract over HTTP:
`python -m orchestrator.mock_batch masar_open_request` with `BALADY_API` and
`MASAR_ROBOT_TOKEN` in the environment.
