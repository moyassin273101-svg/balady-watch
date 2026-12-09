# Review: fix/backend-demo-reliability

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...6ae59d62d555 on 2026-12-09 21:25._

### Verdict
approve

### Findings
None.

### Notes
- **Workflow isolation across database rebuilds:** Adding `tenants.workflow_key` to workflow IDs (`case-<tenant>-<workflow_key>-<case_id>`) combined with activity-level staleness detection (`_stale()`) cleanly prevents zombie workflows on Temporal from mutating newly seeded cases after database resets.
- **Demo users provisioning:** `ensure_demo_users()` provides a safe, idempotent mechanism to ensure required realm users exist locally with `KC_DEMO_PASSWORD` without needing `infra.ps1 reset` or logging credentials, while strictly guarding against production execution and non-local Keycloak endpoints.
- **Arabic copy consistency:** Standardizing on «الوكيل» across user-facing messages aligns backend copy with the web UI, and adding `cli_demo.py` and `name_ar` checks to `test_arabic_copy.py` keeps terminology uniform.
- **API contract updated:** `RobotRunStepOut.name_ar` was added to both `api/schemas_robots.py` and `openapi.json` with matching test coverage in `test_robot_step_labels.py`.
