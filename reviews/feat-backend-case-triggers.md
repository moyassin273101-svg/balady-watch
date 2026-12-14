# Review: feat/backend-case-triggers

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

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

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...d3d0de620608 on 2026-12-14 16:09._

### Verdict
approve with nits

### Findings
1. **[nit]** `tests/test_case_triggers.py:55` — rule 7.1: `patch()` suppresses return type checking with `# noqa: ANN201` instead of specifying a return type hint. Fix: Add an explicit return type annotation, e.g. `-> httpx.Response` or `-> TestClient.Response`.
2. **[nit]** `app/services/case_opening.py:66` — rule 7.1: `_situation()` uses a bare `tuple` return type annotation without type arguments. Fix: Annotate as `-> tuple[Any, ...]`.
3. **[nit]** `api/admin_triggers.py:43` — rule 1.1: `robot_usable` checks `any(r.id == row.robot_definition_id for _, r in robots)` across all allowed templates for the situation rather than verifying compatibility with `row.template_key`. Fix: Scope the check to matching templates: `any(r.id == row.robot_definition_id and t.kind == row.template_key for t, r in robots)`.

### Notes
- Defaults preserve backwards compatibility: `expiring` remains enabled with existing renewal templates while new situations default to disabled, so deployment introduces zero behavioural drift.
- Unserved or disabled robot steps in `app/services/engine.py` fail open gracefully to the assigned person's follow-up step with full audit logging and Arabic timeline notes.
- The scalar subquery refactor in `app/services/assets.py` ensures each asset appears exactly once even if multiple cases (e.g. renewal and suspension) run concurrently.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...75d12906ac81 on 2026-12-14 16:13._

### Verdict
approve

### Findings
None.

### Notes
- Case triggers cleanly decouple license situation workflows (`expiring`, `suspended`, `cancelled`) from code, allowing tenant admins to link situation-specific templates and robots while keeping workflows safe by default on deploy.
- Unserved or disabled robot steps gracefully fall back to human tasks on the timeline with explanatory Arabic copy (`NO_ROBOT_AR`) and write an audited `task.skip` event.
- Asset listing deduplication via a correlated scalar subquery (`func.min(Case.id)`) cleanly handles multiple concurrent cases across distinct situations for a single asset without producing duplicate rows.
- Migration 0020 provides a robust downgrade guard that prevents dropping columns or constraints while non-expiring cases or new robot actions exist.
