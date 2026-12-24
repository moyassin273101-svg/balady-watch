# Review: fix/backend-daily-job-and-uniqueness

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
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
