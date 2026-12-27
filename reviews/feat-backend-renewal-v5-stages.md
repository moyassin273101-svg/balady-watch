# Review: feat/backend-renewal-v5-stages

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: gemini (gemini/gemini-3.8-flash); round 4: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...dc11786cbd1e on 2026-12-27 09:58._

### Verdict
approve

### Findings
None.

### Notes
- Renewal v5 stages architecture cleanly enforces "no stage done without proof" across three distinct boundaries: human task completion (`stage_proof.require`), robot results (`stage_proof.result_problems`), and workflow engine progression (`stage_gate.hold`).
- Safe migration `0031_renewal_stages`: the `downgrade()` implementation guards against accidental data loss by checking for existing staged template steps, manual submissions, and robot action rows before allowing column drops.
- All newly added services (`stage_proof.py`, `stage_gate.py`, `stages.py`, `portal_submission.py`) and test modules strictly stay within the file size (<= 300 lines for code, <= 500 for tests) and function length (<= 60 lines) constraints.
- Generated contract artifacts (`openapi.json`, `web/src/types/api.d.ts`, and `web/src/schemas/generated/zod.gen.ts`) were properly synchronized with the schema changes.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.) - origin/main...4c4588312a18 on 2026-12-27 10:12._

### Verdict
approve with nits

### Findings
1. **[minor]** `app/services/portal_submission.py:49` — rule 1.3 (and AGENTS.md security rule 3): `record()` writes `case.portal_request_no`/`portal_submitted_at`, flushes and records `case.portal_submission` in the audit log *before* the authorization check inside `close_handoff()` (`_handed_task`: 409 not a hand-off, 403 not the assignee and not `tasks:complete_escalated`). Nothing is persisted today only because the route's `_fail()` calls `db.rollback()` (the comment at line 55 and `tests/test_renewal_v5_proof.py::test_the_submission_route_is_for_the_handed_submission_step_only` rely on it); any other caller (CLI, worker, a new route that forgets the rollback) could commit a submission made by someone not entitled to the task. Also, a caller who is not the assignee gets 422/409 from the time/screenshot checks instead of 403.
   Fix: wrap the case write + audit + `close_handoff()` in `with session.begin_nested():` and re-raise `HandoffError` (savepoint rolled back in the service), or resolve/authorize the task first (`is_handoff` + assignee/manager check) and write only after it passes.

2. **[nit]** `app/services/stage_gate.py:69` — rule 1.1: `_hand_back()` picks the owner task with `next(s for s in reversed(steps) if any(k in lacking for k in (s.proof or ())))`, i.e. the last step of the stage that *names* a missing kind, not the step that actually *lacks* it. Correct for the v5 template today (one proof-bearing step per stage; stage 4's `nafath_approval` has no proof), and `app/templates.py::stage_problems()` does not forbid two steps of one stage sharing a proof kind, so a future stage such as two steps both naming `portal_request_no` would hand back the already-proven task.
   Fix: compute the missing kinds per step (`stage_proof.missing(stage_proof.step_items(ev, s))`) and choose the last step of the stage whose own missing list is non-empty (intersected with `lacking`).

3. **[nit]** `app/services/stage_proof.py:177` — rule 1.1: for `portal_screenshot`, `_submission()` ignores `pending`/`task.evidence_file_id` and returns `ev.doc("portal_screenshot")`, the newest `portal_screenshot` document on the case. The proof is always present when the validated document exists, but `StageProof.document_id`/`by`/`at` can point at a different upload than the one attached to the task (`task.evidence_file_id`), unlike `payment_receipt`, which prefers the evidence document.
   Fix: take `ev.doc(doc_id=evidence)` first when it has kind `portal_screenshot`, then fall back to the newest `portal_screenshot` document, then to the robot run's screenshot.

### Notes
- Reviewed the diff against `docs/REVIEW_CHECKLIST.md`, `docs/features/renewal-stages-design.md` and AGENTS.md: the three enforcement layers (`stage_proof.require`, `result_problems`, `stage_gate.hold`/`archive`), the route guard/error registry entries, the audit actions (`case.portal_submission`, `task.proof_missing`, `case.archive`), the `openapi.json` + `web/src/types/api.d.ts` + `web/src/schemas/generated/zod.gen.ts` regeneration and the `0031` migration (downgrade refuses with counts) are consistent and covered by tests.
- Operational note (documented in `docs/features/renewal-v5-stages.md` §4/§8, worth restating in the PR): switching a tenant to v5 requires manually activating `balady_read_nafath` and `balady_attach_documents` (seeded inactive); until a UiPath process for `read_nafath_status` exists, stage 4 goes to `blocked` on a negative reading and cannot be closed by a person by design (`ROBOT_ONLY_KINDS`).
- `0031` downgrade is impossible after `ensure_robot_setup()` has seeded the two v5 robot definitions (they count in `robots`); that is the documented behaviour of §8, not a defect.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...1dc0f46894a9 on 2026-12-27 10:37._

### Verdict
approve

### Findings
None.

### Notes
- Renewal v5 stages implementation is well-layered, cleanly separating the stage views (`stages.py`), stored proof resolution (`stage_proof.py`), and engine gatekeeping (`stage_gate.py`) without introducing a redundant secondary state engine.
- Downgrade safety on migration `0031_renewal_stages` enforces data integrity by halting if staged steps, manual Balady submissions, or stage-specific robot actions exist.
- Endpoint security on `POST /api/v1/tasks/{task_id}/portal-submission` strictly validates authorization, branch scope, task lock, handoff state, and screenshot association before persisting data.
- API contract outputs (`openapi.json`, `web/src/types/api.d.ts`, and `web/src/schemas/generated/zod.gen.ts`) are synchronized and up to date with no manual edits to forbidden frontend files.

**Extra round (owner decision 2026-12-27):** round 4 of feat/backend-renewal-v5-stages, reviewer gemini - the CI type check (mypy baseline) was red after round 3; the owner approved a fourth and final round to push the type-only fix e5fe720 (casts and annotations, no behavior change)

## Round 4

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...e5fe720d0a4e on 2026-12-27 11:28._

### Verdict
approve

### Findings
None.

### Notes
* Strict three-tier enforcement of the "no stage done without proof" invariant across human task submissions/handoffs (`stage_proof.require`), robot result callbacks (`stage_proof.result_problems`), and the workflow engine gate (`stage_gate.hold`).
* Stages are modeled cleanly as an aggregation/view layer over template steps without introducing a secondary workflow engine.
* The API contract (`openapi.json`) and generated web artifacts (`web/src/types/api.d.ts` and `web/src/schemas/generated/zod.gen.ts`) were regenerated and stay strictly synchronized.
* Regression tests verify that legacy v3 and v4 cases remain unaffected and close without requiring stage proof data.
