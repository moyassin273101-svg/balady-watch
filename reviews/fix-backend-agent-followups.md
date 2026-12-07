# Review: fix/backend-agent-followups

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5) - df221a8...3d2e1d218424 on 2026-12-08 02:14._

### Verdict
`changes requested`

### Findings
1. **[major]** agents/renewal/runner.py:84 and app/services/robots.py:`_finish` — rule 1.1 (edge cases): the confidence check runs before the `retry` branch, so a `retry` with confidence below 0.8 becomes a hand-off even though the robot run the agent just queued is still active. `retry` means "waiting for the robot", not a decision. Separately, `_finish` moves any open task to `checking` when a non-gate run ends `done`, with no `is_handoff()` guard. `escalate_failed` and `request_found` do have that guard. A run that finishes after a hand-off therefore overwrites `assigned`/`escalated` with `checking`, while the case stays `waiting_human`. The person's task disappears from "my tasks", and `close_handoff` then refuses it with "not handed to a person". Fix: in `_conclude`, evaluate `retry` with an active run before the confidence threshold. In `_finish`, skip the move to `checking` when `is_handoff(task)`. Add a test for each.

2. **[minor]** agents/renewal/runner.py:177 and app/services/agent_checks.py:`release_check` — rule 1.3 (DB writes): `finally: release_check` commits on a session that may be in a failed state, because only the model-failure path calls `rollback()`. If a tool raises a DB error, the `PendingRollbackError` masks the original exception. It also clears `check_claimed_at` unconditionally. A check that outlives the 15-minute lease would erase the claim of the check that took over, which defeats "one check at a time". Fix: call `session.rollback()` first. Release with `UPDATE … WHERE id=:id AND check_claimed_at = :my_claim`.

3. **[minor]** agents/renewal/runner.py:`_outage_started` — rule 1.1: the outage chain counts only steps with `tool == "verdict"` and an `error`, including the hand-off row the outage itself wrote. If the same task is checked again later (for example after a person returns it) with no successful verdict in between, the first new failure sees the old chain and hands off at once. Fix: stop the scan at the outage hand-off row, or at a `human_decision` step. Add a test.

4. **[nit]** app/services/robot_mock.py:41 and agents/renewal/runner.py:`_handed` — rule 3.1: `select(RobotRun).where(RobotRun.id == run_id)` and `session.get(AgentStep, id)` have no `tenant_id` filter. The id is internal in both cases, but CLAUDE.md says every query filters by tenant. Fix: add the filter.

5. **[nit]** tests/test_agent_core.py:`test_every_decision_reaches_the_live_stream` — rule 8.5: it passes `now=datetime.utcnow()` to `read_events` instead of the pinned `NOW`. Fix: use `NOW`.

6. **[nit]** app/extractor.py:~87 — the `from app.llm_env import …  # noqa: E402` block sits mid-file after `PROVIDER_INFO`. Fix: move it to the top import block.

7. **[nit]** api/stream.py:last line — the `headers=` continuation is still indented for the old `StreamingResponse(` call. Fix: re-indent it.

### Notes
- `pyproject.toml` raises `google-genai` to `>=3.7`. The extractor shares this dependency, so run the extractor tests and `python cli.py test-llm` against 3.x before merging.
- The robot contract now allows `check_status` with an empty `request_number`. The owner's `Action_CheckStatus.xaml` needs that branch before `check_status` can run without a request number in production. The DECISIONS entry already says so.
- Review round 1's fix (a `done` status check never unlocks a second submission) is covered by `test_status_check_that_finds_the_request_never_resubmits`.
- The AGENTS.md Codex-owed rows and the `.env.example` entries for the new variables are present.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5) - df221a8...3dcb71aa7f39 on 2026-12-08 02:17._

### Verdict
changes requested

### Findings
1. **[major]** app/services/robot_views.py:53 (untouched, but this diff changes what it feeds) — rule robots/guards: `can_run_robot` is still true for any task in `OPEN_TASK_STATES`. This diff adds two cases where `request_run` refuses an open task: a handed-off task (`next_definition` raises 409) and a task after 3 failed runs. The button would show and then fail with 409. Fix: make `can_run_robot` false when `is_handoff(task)` and add a test. The same applies to `robot` on a submit step whose next run is `check_status`: the contract says the web must show the run's own `robot`/`action`, so it should be derived from `next_definition`.

2. **[major]** app/services/agent_checks.py:62-76 and agents/renewal/runner.py:166 — claim race: `checkable_task` validates the case state, but `claim_check`'s atomic UPDATE only filters on task state and lease. A case closed or cancelled between the two steps would still be claimed and set back to `in_progress` by `set_case_state` (agent_checks.py:73), reopening a closed case. Fix: join or filter on the case state in the UPDATE (or re-check it after the claim and roll back), and add a test.

3. **[minor]** agents/renewal/runner.py:147-150 — `UsageLimitExceeded` and `UnexpectedModelBehavior` are subclasses of `AgentRunError`. They are deterministic failures, but they are recorded as "model unavailable" and retried until the 24-hour outage handoff. The reason shown to the licensing manager then says "خدمة الـ LLM غير متاحة" when the cause was the agent looping. Fix: catch these separately and hand off at once with an accurate reason, or at least record a distinct error kind.

4. **[minor]** app/services/handoff.py:54-62 — `hand_to_human` leaves a stale `assignee_id` when nobody can be assigned (`person is None`) and the task had an assignee, such as the submitter of a human step. The task becomes `escalated` but still shows the old assignee in `/me/tasks`. Fix: set `task.assignee_id = person.id if person else None`.

5. **[minor]** app/services/robot_guards.py:42-62 — rule file-size/clarity: `needs_status_check` returns `True` only for a launched submit. A `submit_renewal` that failed before launch is treated as safe. The `abandon` and `TAB_CLOSED` paths can finish a run whose `launched_at` is set after the robot started, so correctness depends on `launched_at` being set at ready-to-launch time. Add a test of the `ready` → tab-closed-before-start path to pin this.

6. **[nit]** pyproject.toml:15 — `google-genai>=3.7` is a major bump for the extractor too, justified only by a resolver comment. Extractor tests mock the SDK, so a break would not show up. Confirm that `python cli.py test-llm` works with Gemini on the new version.

7. **[nit]** app/services/agent_checks.py:25 — `__all__ = ["hand_to_human"]` only affects star imports and is misleading next to the many other public names (`CheckError`, `MAX_REJECTIONS`, …). Use `from … import hand_to_human as hand_to_human` or drop it.

### Notes
- The size rules are met. `robots.py` shrinks, and the new files stay under 300 lines.
- `docs/DECISIONS.md` states that `Action_CheckStatus.xaml` in the owner's UiPath project needs an empty-`request_number` branch. This is an external dependency, so the PR description should call it out.
- The PR touches permissions (`tasks:complete`, `complete_escalated`). The AGENTS.md Codex-owed rows are added, which is good.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...660c8947353a on 2026-12-08 02:28._

### Verdict
owner approval

### Reason
round 3 fixes 660c894: robot button follows guards, no claim on closed case, loop handoff, stale assignee (reviewed by owner)

### Approved commits
- 660c894 fix: review round 3 ÔÇö button follows the robot guards, no claim on a closed case

### Findings
None.
