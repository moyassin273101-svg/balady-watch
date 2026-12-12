# Review: fix/backend-api-audit

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...d22097ff8bea on 2026-12-12 17:19._

### Verdict
approve

### Findings
None.

### Notes
- **Rule 10 completion:** Full audit coverage is now implemented across all state-changing operations and lifecycle events (`case.open`, `case.close`, `check.run`, `robot_run.*`, `document.upload`, `asset.*`, `task_link.use`, and demo seed), with `outcome` and `request_id` properly tracked.
- **Architectural guard:** The test `test_every_changing_route_is_audited_or_exempt_with_a_reason` in `tests/test_audit_api.py` provides an excellent automated barrier against future un-audited state-changing endpoints.
- **Append-only integrity:** Adding columns in migration 0016 without SQLite table re-creation preserves the SQLite triggers from migration 0005, and downgrade compatibility is verified by unit tests.
- **DoS protection on denied logging:** Routing suspended user refusals through `limit_signed_in` before raising 403 ensures that suspended or unauthorized accounts cannot flood the append-only `audit_log`.
- **Codex review owed:** As recorded in `AGENTS.md`, this PR modifies authorization, token usage, and audit paths and remains on the owed list for an independent Codex round after 2026-12-22.
