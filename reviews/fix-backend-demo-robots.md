# Review: fix/backend-demo-robots

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...1802c231c04f on 2026-12-15 13:04._

### Verdict
approve

### Findings
None.

### Notes
- Clean addition of `HAS-002` to `demo-seed` with explicit stage handling for `awaiting_robot` stopping at the `submit_renewal` step.
- The unit test `test_the_robot_operator_has_a_run_button_right_after_seeding` thoroughly validates both the positive permission check for `robot.operator` and negative check for `licensing.manager`.
- The feature handoff document `docs/features/demo-robots.md` provides clear specifications for the frontend session regarding `/robots` UiPath vs. mock mode without crossing ownership boundaries into `web/`.
- Future API extension (`GET /robot-tasks`) is properly recorded in `docs/REVIEW_BACKLOG.md`.
