# Review: fix/backend-duplicate-run-guard

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to opencode/deepseek-v4.1-flash-free:** coderabbit-cli: usage/rate limit reached

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: usage/rate limit reached) - origin/main...7e45df80ee62 on 2026-12-30 09:52._

### Verdict
approve with nits

### Findings
1. **[minor]** `docs/features/robot-console.md:47` — rule 10.2: the handoff still says that in the one-owner contest "the other gets 409 («هذا التشغيل محجوز بالفعل أو غير جاهز للبدء»)" (`TAKEN_AR`). That is only true for a console's `reserve` after a browser launch. `reserve()` calls `robots._launch`, which sets `launched_at`, so a browser `POST /robot-runs/{id}/launch` after a console reserved the run is refused by `robot_guards.launch_refusal` with `LIVE_AR` and `code: run_already_live` (not `TAKEN_AR`). `tests/test_robot_console.py::test_an_operator_cannot_launch_a_run_a_console_holds` asserts only the 409 status, so the drift is not caught. Fix: rewrite that sentence to say which direction gets `TAKEN_AR` and which gets `run_already_live`/`LIVE_AR`, and assert `(status, code, message)` in that test (the service case is already asserted in `tests/test_robot_duplicate_launch.py::test_a_run_a_console_started_is_not_launched_from_a_browser`).

2. **[nit]** `docs/features/case-detail.md:228` — rule 10.2: the case-detail handoff (which owns the run card and «تشغيل على جهازي», line 132) still lists under "Not handled yet (the second hardening PR)" that "two tabs of one browser can start the same process together (the one-job rule is per tab)". For the same ready run the server now refuses the second tab (409 `run_already_live`) and nothing is started; the sentence now holds only for two different runs/accounts of the same process. The paragraph also does not mention the user-visible effect: the card still shows the button for a run launched elsewhere and the refusal arrives only on click. Fix: update §8 (and the role table at line 132) to state the server-side refusal and link this change.

### Notes
- The core change looks right: `live_launch` is tenant-, account- and process-scoped; the rule is enforced by a single conditional UPDATE (`claim_launch` with `launched_at.is_(None)`), so two concurrent launches settle on one winner; a refused launch writes no audit row and leaves the first launch's token hashes untouched (`tests/test_robot_duplicate_launch.py`, `tests/test_robot_console.py`, `tests/test_audit_coverage.py`; `docs/AUDIT.md` is consistent with the code). `openapi.json` and `web/src/types/api.d.ts` are regenerated; `web/src/schemas/generated/zod.gen.ts` carries no descriptions, so it needs no change.
- `web/` files outside the generated outputs still describe the old semantics: `web/src/lib/robot.ts:39` ("a fresh launch block … old tokens stop working") and `web/src/lib/robot-launch.ts:38-41` ("The request itself replaces the run's tokens"). The backend may not edit them; ask the frontend owner to update (behaviour is fine: the 409's Arabic `detail` is shown by `runRobotAction`).
- The card still offers «تشغيل على جهازي» for any ready run this tab did not launch (`web/src/lib/robot-cancel.ts:35`), including one already launched by a console or another tab; the user learns it on click. As designed ("the server decides"), but `run_item` exposes no `launched_at`, so consider adding it (additive) as a follow-up so the card can hide a button that can only 409.
- Stale docstrings left from the old behaviour: `app/services/robots.py:8` ("launches or re-launches runs") and `tests/test_robot_console.py:263` ("a launch would re-issue them"); harmless, worth rewording when touching them next.
- Only the diff was provided; checklist 9 (MCP verification section), 6.3 (behaviour change called out in the PR description) and 10.3 (Claude security-review section) could not be checked here — confirm them in the PR before the round.
