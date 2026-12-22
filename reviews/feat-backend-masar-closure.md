# Review: feat/backend-masar-closure

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...69adb3667cd4 on 2026-12-22 14:18._

### Verdict
changes requested

### Findings
1. **[major]** app/services/masar_manual.py:70 — rule coderabbit: **A manual reply can reopen a case that closed after the reply started.** The case state is read before the request lock, and nothing rechecks it after the lock. If a closure commits in that gap, the reply overwrites the closed case with `in_progress` and marks the task done. The request lock does not prevent this, because closure paths never take it. Lock the case row and reload the case and task after the request lock. Reject the reply with the existing 409 when the case is no longer active or the task is no longer waiting. Do this before `finish_task` runs. The window runs from the task read at line 42 to the write at line 70, not only the lock wait at lines 48-50. The reply path reads the task state at line 62 from the same earlier snapshot. Severity is major. A closed case can resume as `in_progress`, its closure can be undone, and the audit log records a reply that was never valid.
2. **[major]** app/services/closure_decision.py:45 — rule coderabbit: **Concurrent closure decisions can transfer the same license twice.** Two requests for one closure task can both pass the unlocked state check at `app/services/closure_decision.py:45-47`. When they choose different target branches, the target lock does not serialize them. The second request then commits after the first. Its transfer overwrites the asset's branch, and both closure audit and timeline entries persist. The same-target case is not affected. There, the target lock and the license-presence check reject the second request with a 409 and a rollback. Lock the task row before the state check, then reload the task so the check sees the committed state. <details> <summary>Step by step</summary> 1. Request A and request B load the same assigned closure task through `_task`, which takes no lock. (app/services/closure_decision.py:45-47; app/services/human_tasks.py:45-55) 2. Request A locks target branch T1 and sets the asset's branch to T1. (app/services/closure_decision.py:71-73) 3. Request B locks a different target, T2, and sets the asset's branch to T2 before A commits. (app/services/closure_decision.py:71-73) 4. Request A commits. Request B's task write then proceeds after A'
3. **[minor]** tests/test_masar_closure.py:115 — rule coderabbit: **The future-reply case in this test fails after 2027-06-01.** The test sends a fixed `replied_at` value, `2027-06-01T09:00:00+03:00`, and expects a 422 because the time is in the future. The API route does not pass a clock, so validation uses the live UTC time. After that instant the timestamp is in the past, validation accepts it, and the test fails in ordinary runs. Nothing in `tests/conftest.py` freezes the clock. Build the future timestamp from the current time instead, for example one day after the current UTC time with the `+03:00` offset. Alternatively, patch the clock that the service uses in this test.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...0181c1353a4d on 2026-12-22 15:58._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
