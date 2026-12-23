# Review: fix/backend-batch-results

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...e1c9d3572ee7 on 2026-12-23 13:23._

### Verdict
approve with nits

### Findings
1. **[minor]** api/schemas_masar.py:51 — rule coderabbit: **Apply the range check before result dispatch.** For a waiting task with a valid claim, `status="failed"` and `match_score=1.5` now reach `_failed`. That path stores the item and returns `recorded` without calling `_check_match` (app/services/masar_results.py:160-168, app/services/masar_results.py:269-294). Existing-request paths also return before the check (app/services/masar_results.py:184-190). The removed schema constraints covered these paths. Move the optional score-range check to common per-item validation. Keep the branch-confidence requirement specific to opening a request.
2. **[minor]** app/services/masar_results.py:84 — rule coderabbit: **A late result can pass the lease check after its lease expires.** `open_results` and `reply_results` read the clock once for the whole batch. Each item then waits on the task row lock in `claimed_task`. If that wait ends after `batch_claimed_until`, and the claim id is unchanged, `check_claim` still compares the lease end with the batch-start time and passes. The result is then accepted after its lease has ended. Three `check_claim` calls use the batch-start time: - app/services/masar_results.py:165 (`_open_item`, failed results) - app/services/masar_results.py:193 (`_opened`) - app/services/masar_replies.py:105 (`_item`) The lock query sets no lock timeout, so the wait is not bounded. The window opens only when another transaction holds the task row longer than the remaining lease. A short wait does not reach the lease end. Read the clock after `claimed_task` returns, and pass that time to `check_claim`. Keep the claim id comparison unchanged. Keep the `now` argument, so tests can still set the time. Pass `now` through unchanged and fall back to `utc_now()` after the lock. <details> <summary>Step by step</summary> 1. `open_results` sets `at` once for the batch. (app/services/mas

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...e7a48243f637 on 2026-12-23 13:37._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/masar_results.py:81 — rule coderabbit: **Avoid the task-to-case lock inversion** A robot reply and a manual reply for the same task can deadlock. Use a lock strategy that prevents this cycle while still serializing robot results. <details> <summary>Step by step</summary> 1. **The robot locks the task first.** (app/services/masar_results.py:77-84) 2. A manual reply locks the case, then waits for that task. (app/services/human_tasks.py:58-66) 3. The robot inserts a `RobotRun`; its case foreign-key check waits for the case lock. (app/services/masar_replies.py:121-131, app/services/masar_results.py:98-114) **Expected** — Both operations finish without a deadlock. **From code** — PostgreSQL can abort either transaction. If it aborts the robot transaction, the item returns `invalid` instead of being recorded. </details>

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...65187cc6933d on 2026-12-23 14:24._

### Verdict
approve with nits

### Findings
1. **[minor]** api/schemas_masar.py:51 — rule coderabbit: **Reply results can store an out-of-range `match_score`.** Reply items skip the per-item range check that open results apply. The shared schema no longer bounds `match_score`, so a reply item with `match_score=7` reaches `run_row`. That function stores the whole item in `robot_runs.result_json`. Before this change, the schema rejected the batch with 422. Reply decisions do not read the score, so the impact is limited to the stored record. Apply the same per-item check to reply items before they are recorded.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
