# Review: fix/backend-agent-followups

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - df221a8...8fa5be07d1b9 on 2026-12-08 02:08._

### Verdict
changes requested

### Findings
1. **[major]** app/services/robot_guards.py:36 (`needs_status_check`), tests/test_agent_followups.py:`test_status_check_runs_before_a_new_submission_after_tab_closed` — rule: no blind re-submission (DECISIONS 2026-12-08, robot contract §1). A `check_status` run that ends `done` counts as proof that nothing needs re-checking, so `submit_renewal` may run again. A `done` status check on a request that exists (the test uses `request_number: "REQ-1", status: "submitted"`) means the portal already has the application, and the next run submits a second one. Only `REQUEST_NOT_FOUND` proves nothing was submitted. The test asserts the duplicate path (`again.action == "submit_renewal"`). Fix: when the status check finds an existing request, don't allow `submit_renewal`. Either complete the submit step with that `request_number` or hand it to a person. Allow a new submit only after `REQUEST_NOT_FOUND`, and change the test to match.

2. **[minor]** app/services/agent_checks.py:`request_agent_run` — rule: DECISIONS says the robot guards apply "for the operator's button and for the agent alike". The agent path bypasses `robot_guards.next_definition()`. It neither refuses a hand-off task nor applies the status-check-first rule. Today agent_check steps only use `verify_payment`, so nothing breaks yet. Fix: route it through `next_definition()`, or add a test and comment that agent_check steps never carry `submit_renewal`.

3. **[minor]** app/services/handoff.py:`_handed_task` — rule: authorization goes through `app/authz.py` POLICY (CLAUDE.md "Code rules"). Manager rights come from the hard-coded `MANAGER_ROLES` plus `cases:read`, not from a POLICY action. Any assignee with `cases:read` can close. Fix: add a POLICY action (e.g. `tasks:complete`) and check `principal.can()` for it. The P2.5 endpoint must also depend on `require(...)`.

4. **[minor]** app/services/handoff.py:`close_handoff` — the live-panel summary falls back to `principal.email` when there is no display name. Agent steps are streamed to every viewer of the case, so this exposes an email address. Fix: use the display name only, or a role label.

5. **[nit]** api/stream.py:`stream_case_events` / openapi.json — the 200 schema has both `oneOf` and `type: string`, which is contradictory for code generators. The docs mention it. Fix: drop `type: string` if the generator allows, or confirm that `web/` codegen handles it.

6. **[nit]** agents/renewal/llm.py:5 — imports the private names `_env` and `_ollama_host` from `app.extractor`, which is an oversized file that must not grow. Fix: expose public helpers in a small new module.

### Notes
- Size rules are respected: `robots.py` shrank and no new file exceeds the limits.
- Tenant filters, the tools registry test, and the migration with a working downgrade look correct.
- The PR touches auth and permissions, so it owes the Codex round after 2026-12-22 (already listed in AGENTS.md).
