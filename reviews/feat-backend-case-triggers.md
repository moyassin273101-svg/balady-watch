# Review: feat/backend-case-triggers

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...1171c47335df on 2026-12-14 15:54._

### Verdict
approve

### Findings
None.

### Notes
- Case triggers cleanly decouple template definitions in code from tenant-managed activation links and robot assignments, with default rows ensuring backwards-compatible behavior.
- The automatic skipping of unserved robot steps (`_skip_unserved`) with timeline notices and audit logs prevents cases from getting stalled when a robot is not linked or is disabled.
- License intake cleanup (`intake-cleanup`) correctly uses `skip_locked=True` and cross-checks active documents to prevent deleting files currently in use or in flight.
- Excel imports through CLI and API now uniformly enforce the versioned supersede plan rather than updating license expiry dates in place.
- Migration `0020_case_triggers` downgrade guards against data loss by refusing to downgrade while non-expiring cases or new robot action definitions exist.
