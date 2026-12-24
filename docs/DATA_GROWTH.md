# Data growth and the one-current-license rule (report)

Report only (`fix/backend-daily-job-and-uniqueness`, 2026-12-24): nothing here deletes data.
`audit_log` stays append-only (DB triggers). A retention change is its own PR with the
owner's decision.

## Tables that only grow

| Table | Written by | Indexes today | Proposed retention |
|---|---|---|---|
| `case_events` | every live change of a case (outbox of the SSE stream and the relay) | `tenant_id`; (`case_id`, `id`) | keep the events of open cases; for closed cases keep 1 year, then delete (the case, its tasks and `agent_steps` keep the history) |
| `audit_log` | every sensitive operation and refusal | `tenant_id`; `at` | **append-only, never deleted by the app.** Archive to cold storage (a monthly export) after 2 years if the size calls for it; an owner decision |
| `agent_steps` | the case timeline (agent, engine, people) | `tenant_id`; (`case_id`, `id`); `task_id` | keep while the case exists (it is the case's history) |
| `robot_run_steps` | robot milestones, with optional screenshots in S3 | `run_id`; `tenant_id` | keep rows; delete the **screenshots** from S3 after 180 days for runs that ended `done` (the result and the license PDF stay) |
| `robot_runs` | each robot run | `task_id`; `case_id`; `tenant_id`; (`portal_account_id`, `status`, `id`); two partial unique locks | keep (small: one row per run) |
| `notifications` | emails to people | (`status`, `id`); `user_id`; `task_id`; `tenant_id` | delete `sent` rows after 1 year; keep `failed` until looked at |
| `alerts` | daily check, violations, the late daily job | `tenant_id`; `violation_id`; the daily-job partial unique | keep 1 year for `license` alerts of closed situations (a renewal already clears the license's alerts) |
| `violation_runs` | one row per snapshot run | `tenant_id`; unique (`tenant_id`, `run_key`) | keep (one row a day per tenant) |

Indexes: the queries that read these tables go by case, run, task or status, and each has an
index; a time-range purge of `case_events` or `notifications` would need an index on
`created_at` (to add in the retention PR, not before).

## One current Balady license per branch

Findings in the code (what the model allows today):
- `supersede.current_versions` returns a **list**: several current rows of a kind are possible
  in data that predates versions.
- Kind `other` legitimately keeps several current documents per branch (a pick replaces one,
  `VERSIONED_EXCEPT`).
- A **cancelled** license stays current (it is not superseded) and the transfer of #143 can
  bring an active license next to it in the target branch.
- Only `supersede.lock_branch` serializes saves today; there is no DB constraint.

Owner's rule (2026-12-24): one current Balady license per branch, cancelled ones excepted. The
partial unique index `(tenant_id, branch_id, kind) WHERE kind = 'balady' AND status <>
'cancelled' AND superseded_at IS NULL` is **not added yet**: the owner first runs this
read-only query on the real data; if it returns even one row, the rule is not added and the
model is reviewed with the owner.

```sql
SELECT tenant_id, branch_id, COUNT(*) AS n, string_agg(id::text, ',') AS ids
FROM assets
WHERE kind = 'balady' AND status <> 'cancelled' AND superseded_at IS NULL
GROUP BY tenant_id, branch_id HAVING COUNT(*) > 1;
```

When it returns nothing, the migration adds the index and stops with the duplicate rows
printed (never deleting) if any appeared meanwhile; a Postgres test runs two concurrent saves
and checks that one current license is left.
