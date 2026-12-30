# Review: fix/backend-duplicate-run-guard

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to opencode/deepseek-v4.1-flash-free:** coderabbit-cli: usage/rate limit reached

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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: usage/rate limit reached) - origin/main...626fbdd2dce5 on 2026-12-30 09:57._

### Verdict
approve with nits

### Findings
1. **[minor]** `app/services/robot_guards.py:122-125` — rule 1.1, 1.2: `launch_refusal` returns the duplicate-launch refusal for any refused launch while a live run of the same process exists on the account, including a request for a run that is already finished (`done`/`failed`/`expired`/`cancelled`). For such a run `claim_launch` (`app/services/robot_console.py:91-102`) fails because the status is not `ready`, then `live_launch` (`robot_guards.py:106-116`) finds the account's current live run, so the caller gets `409` with `code: run_already_live` and `X-Run-Id` naming a *different* run. `docs/API_CONTRACT_P2.md:388-394` promises `run_already_live` + the live run's id only for a launched `ready`/`running` run and for a `queued` run; for any other non-`ready` run the contract says a plain 409 ("Not `ready` → **409**"). A stale tab that retries `POST /robot-runs/{id}/launch` on an old run is told another run is live (with its id) instead of that this run is not ready. Fix: keep the `LIVE_CODE` answer only when the requested run is `queued` or is itself the live run; otherwise answer `TAKEN_AR` with the requested run's id:
   ```python
   live = live_launch(session, run)
   if live is None or run.status not in ACTIVE_RUN_STATUSES:
       return RobotError(TAKEN_AR, 409, int(run.id))
   return RobotError(LIVE_AR, 409, int(live.id), code=LIVE_CODE)
   ```
   and add a regression test to `tests/test_robot_duplicate_launch.py` (a finished launched run of the same process/account while its successor is live → `TAKEN_AR`, `code is None`, `X-Run-Id` = the requested run).

### Notes
- Verified good: `claim_launch` and `reserve` both gate on `launched_at IS NULL` in one conditional UPDATE (one winner under PostgreSQL READ COMMITTED; covered by the new tests); `_release` (`robot_console.py:230-240`) clears `launched_at` with the token hashes so a released reservation is launchable again; `live_launch` filters `tenant_id` on both `robot_runs` and `robot_definitions` (proved by `test_another_tenants_live_run_is_not_in_the_way_and_is_never_shown`); `app/services/robots.py` stays at its pre-PR length (exempt file did not grow); `LIVE_AR` is MSA ("ثانية", no colloquial forms); `ERROR_CODES` / `openapi.json` / `web/src/types/api.d.ts` all carry `run_already_live`.
- `docs/DECISIONS.md`: the 2026-12-30 owner rule ("one live launch per robot process and portal account") is cited in code comments (`app/services/robot_guards.py:18`) but has no entry in the decisions log (newest row is 2026-12-28); add a line if the owner wants it logged like 2026-12-28.
- Process, not code: `docs/REVIEW_GATE.md` "Codex reviews still owed" (after 2026-12-22) covers PRs touching robot callbacks/tokens; this branch changes when launch/callback token hashes are issued and cleared, so the owner may owe it a Codex round and a row in that table.
- Stale comments in `web/` (frontend-owned, untouched by this diff): `web/src/lib/robot.ts:39` ("old tokens stop working") and `web/src/lib/robot-launch.ts:38-41` ("The request itself replaces the run's tokens") now contradict the server rule ("The first launch keeps its tokens"); ask the frontend session to update them.
- Text nit: `docs/API_CONTRACT_P2.md:466` puts the new clause and the next sentence on one ~120-character line while the rest of the paragraph wraps near 100; rewrap it.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: usage/rate limit reached) - origin/main...cdedaee15caa on 2026-12-30 10:03._

### Verdict
approve with nits

### Findings
1. **[nit]** `tests/test_robot_duplicate_launch.py:238-241` — rule 4.3: the other tenant's `RobotRun` is inserted with `case_id=9001, task_id=9001` and no `Case`/`Task` rows exist (`case_id`/`task_id` are non-nullable FKs, `app/models/robots.py:111-112`). It passes only because unit tests run on SQLite with foreign keys not enforced; the same insert fails on PostgreSQL if this file ever runs against it. Fix: create the other tenant's case and task (e.g. via the `world` helpers with a second tenant) and use their ids, or at least assert the ids come from real rows.
2. **[nit]** `tests/test_robot_duplicate_launch.py:203` — rule 8.1: the test reaches `robot_console.timedelta…`, a `datetime` name that only exists in that module through its own `from datetime import …` import. Fix: `from datetime import datetime, timedelta` in the test and drop the module-qualified access.
3. **[nit]** `docs/features/case-detail.md:228` — rule 10.2: the case-detail handoff (frontend-owned section) still claims under "Not handled yet" that "two tabs of one browser can start the same process together (the one-job rule is per tab)"; for the same ready run the server now refuses the second tab, so the sentence holds only for different runs/accounts of the same process, and §8 does not mention the 409 `run_already_live` a launched-elsewhere card produces on click. Fix: the backend may not edit this file — record it under the PR's "Requests to other owners" for the frontend session, with the replacement wording.

### Notes
- Round-2 finding verified fixed: `robot_guards.launch_refusal` (`app/services/robot_guards.py:119-126`) returns `TAKEN_AR`/requested-run id when `live is None or run.status not in ACTIVE_RUN_STATUSES`, and `LIVE_CODE` + the live run's id only when the requested run is still active (`queued`) or is itself the live run; regression test `test_a_finished_run_is_only_not_ready_whatever_runs_on_its_account` (`tests/test_robot_duplicate_launch.py:182-194`) pins it, and `docs/API_CONTRACT_P2.md` matches.
- The rule holds end-to-end: `claim_launch` gates on `launched_at IS NULL` in one conditional UPDATE, so two launches settle on one winner; a refused launch writes no audit row and leaves the first launch's token hashes untouched; `_release` clears `launched_at` + token hashes so a released reservation is launchable (`test_a_released_reservation_may_be_launched`); `live_launch` filters `tenant_id` on both tables (proved by the other-tenant test). `openapi.json` / `web/src/types/api.d.ts` regenerated, `tests/test_robot_console.py` asserts `(409, "run_already_live")`, `docs/AUDIT.md` consistent.
- Still open from round 2: no 2026-12-30 entry in `docs/DECISIONS.md` while the code (`robot_guards.py:18`) and `docs/rpa/BALADY_ROBOT_CONTRACT.md` cite the owner rule by date; and `web/src/lib/robot.ts:39` / `web/src/lib/robot-launch.ts:38-41` still describe token replacement — frontend-owned, so list both with finding 3 under "Requests to other owners".
- `run_item` still exposes no `launched_at` (`app/services/robot_views.py:101-115`), so the card offers «تشغيل على جهازي» for a ready run launched by another tab or a console and the user learns on click; acceptable as designed ("the server decides") and an additive follow-up if the frontend wants to hide the button.
- This is the third and last allowed AI round; no blocker or major is open on the diff. Checklist 9 (MCP verification), 6.3 (behaviour change in the PR text) and 10.3 (Claude security-review section) are still not checkable from the diff alone — confirm in the PR before push.
