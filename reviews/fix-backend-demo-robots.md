# Review: fix/backend-demo-robots

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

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

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...d1fa132fad48 on 2026-12-15 14:09._

### Verdict
approve

### Findings
None.

### Notes
- The demo seed correctly positions branch `HAS-002` at step `submit_renewal` so `robot.operator@deraah.test` has an actionable robot run task immediately after running `demo-seed`.
- `tests/test_demo_seed.py` asserts both the positive permission for `robot.operator` and negative permission for `licensing.manager`.
- The frontend specification for `/robots` diagnostic panel in `docs/features/demo-robots.md` clearly details the mock vs UiPath states without requiring API contract modifications.
