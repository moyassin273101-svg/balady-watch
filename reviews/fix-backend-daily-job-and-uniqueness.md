# Review: fix/backend-daily-job-and-uniqueness

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...df459807caf1 on 2026-12-24 15:16._

### Verdict
changes requested

### Findings
1. **[major]** app/services/daily_job.py:45 — rule coderabbit: **Report cleanup failures before recording job success.** If S3 refuses a draft deletion, `_drafts` increments `draft_files_failed`. `cleanup_tenant` commits an audit row with outcome `failed`, then returns the counts (app/services/intake_cleanup.py:53-59, app/services/intake_cleanup.py:92-98). This call discards those counts. `run_all` then updates `last_success_at`. With a persistent delete-permission error, expired files remain, but daily-job monitoring continues to report successful runs. Check the returned counts and report failure when `draft_files_failed` is nonzero. Preserve committed cleanup progress so subsequent runs can retry the remaining drafts.
2. **[major]** workflows/daily.py:93 — rule coderabbit: **Worker restarts can unpause a paused daily-job schedule.** On every worker start, `ensure_schedule` replaces the existing schedule with `wanted`. `wanted` does not set a state, so its default state has `paused=False`. The update callback ignores the current schedule description, so an operator pause can be cleared when the worker starts. The daily check and cleanup can then run again without the operator's approval. Carry the current schedule's `state` into the update before it is returned. Do not reset `paused` to the default. The stale check treats a paused schedule as a stale case, so pausing is an operator state that this code should keep.
3. **[minor]** alembic/versions/0029_job_runs.py:64 — rule coderabbit: **Prevent silent loss of job history during downgrade.** If `job_runs` contains records but no `daily_job` alerts exist, the downgrade guard passes. Line 64 then deletes all recorded success, failure, and error information. Before any downgrade DDL, reject the downgrade when `job_runs` is nonempty, or preserve its data. An empty table can still be dropped. As per coding guidelines, “never drop data: a retired table is renamed or kept.”

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...a32f9e4c3435 on 2026-12-24 15:23._

### Verdict
changes requested

### Findings
1. **[major]** app/services/daily_job.py:79 — rule coderabbit: **Keep status-write failures inside the tenant failure boundary.** If `_row()` or this commit fails, the exception bypasses the handler at app/services/daily_job.py:68-71. `run_all()` then stops before it attempts the remaining tenants. This violates the stated per-tenant isolation contract. The daily check and cleanup can already have committed, so rollback does not undo their completed work. Add a failure boundary around status persistence. Roll back and log a status-write failure, then continue with the next tenant. Preserve normal status recording when persistence succeeds.
2. **[major]** workflows/daily.py:51 — rule coderabbit: **A timed-out daily job can overlap its own retry.** `daily_job_activity` is a sync function, and `retry_policy=None` leaves the server's default retry policy in place. When `run_all` runs longer than two hours, the server records a timeout and schedules another attempt. Nothing stops the first attempt's thread, so two `run_all` calls can run at the same time. Repeated timeouts can hold the worker's activity slots and executor threads that case activities also use. Set the required behavior: a timed-out `daily_job` attempt must not run concurrently with a later attempt. Choose the mechanism explicitly. Options include a retry policy with a single attempt, which leaves recovery to the next scheduled run, or bounding the database and storage work inside `run_all` so it finishes within the timeout. <details> <summary>Step by step</summary> 1. The schedule starts `DailyJobWorkflow`. (workflows/daily.py:55-63) 2. The workflow runs `daily_job_activity` with a two-hour start-to-close timeout and `retry_policy=None`. (workflows/daily.py:50-52) 3. The activity is a sync function that calls `daily_job.run_all(SessionLocal)`. (workflows/daily.py:38-40) 4. The worker runs sync activities on `a
3. **[minor]** alembic/versions/0029_job_runs.py:19 — rule coderabbit: **Add the `0029_job_runs` revision to the migration list in `docs/LAYOUT.md`.** `docs/LAYOUT.md` keeps the list of Alembic revisions. The file says that a PR that adds a module adds its line there. The list ends at `0026`, so the new `0029_job_runs` revision has no entry. Add one after `0026`.
4. **[minor]** app/services/daily_job.py:126 — rule coderabbit: **Status can report no last success with `stale=false`.** `status()` reads the last success twice. Line 125 reads it directly. Line 126 reads it again inside `is_stale()` (line 93). On PostgreSQL, the default READ COMMITTED level gives each statement a fresh snapshot. If `run_all` commits a success between the two reads, the response mixes two states of `JobRun`: - **No earlier success:** the first read returns `None`. The second read returns the new time. The response shows `last_success_at: null` with `stale: false`. - **Earlier success older than 26 hours:** the first read returns the old time. The second read returns the new time. The response shows the old time with `stale: false`. The window lasts milliseconds, and the job runs once a day, so the mismatch is rare. Read the last success once in `status()`. Compute `stale` from that same value, using the staleness rule from `is_stale()`.
5. **[minor]** workflows/worker.py:62 — rule coderabbit: **A failed schedule setup leaves the daily job unscheduled until the worker restarts.** If `ensure_schedule` raises during worker startup, the worker logs the error and continues. Nothing in the worker calls `ensure_schedule` again while the process runs. Restoring Temporal connectivity does not create the schedule. The daily job, which runs the license check and intake cleanup for every tenant, does not run until a restart. The hourly `stale_loop` raises a critical `daily_job` alert for each tenant without a recent success, so operators see the gap within the first hour. The only recovery is a worker restart. The failure can happen on any startup, not only the first deployment. If a schedule already exists, a failed update leaves the previous definition in place. Retry schedule creation in a background task with backoff, and stop retrying when `stop` is set. Keep case processing running during the retries.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...4ff38f50fc8f on 2026-12-24 15:28._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/daily_job.py:73 — rule coderabbit: **Record each tenant's result with its completion time.** `at` is the batch start time. Passing it to `_record` makes both success and failure timestamps precede the operations they describe. This can make `status()` report a successful job as stale too early. Read the completion time per tenant, with an injectable clock for deterministic tests. <details> <summary>Step by step</summary> 1. `run_all` captures `at` before processing tenants. (app/services/daily_job.py:58) 2. The first tenant takes 90 minutes. The second tenant then succeeds. 3. **The second tenant's success receives the batch start time**, 90 minutes before completion. (app/services/daily_job.py:73, app/services/daily_job.py:81-86) 4. If the next daily run is missed, `status()` reports stale 26 hours after the batch started, although only 24.5 hours have elapsed since that tenant succeeded. (app/services/daily_job.py:102-106, app/services/daily_job.py:135-139) **Expected** — Freshness measures elapsed time since the tenant's last success. **From code** — Freshness measures elapsed time since that successful batch started. </details>

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
