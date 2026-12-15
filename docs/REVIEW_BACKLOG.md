# Review backlog

Minor and nit review findings parked until after the management demo (owner, 2026-12-15:
one non-Claude round per PR unless it finds a blocker or major; minors and nits wait here).
One line per finding: PR, file, what, suggested fix. Remove a line when its fix merges.

## Web

- #96 `web/src/app/assets/upload/use-license-upload.ts`: the hook wiring of "saved result on reopen" and "404 or `draft_expired` clears the address" has no test. Move both rules into pure helpers in `lib/license-intake.ts` and test them.
- #96 `docs/features/license-intake.md`: the 2026-12-15 browser-check bullet sits under the 2026-12-14 heading, and "Last updated" still says 2026-12-14.
- #96 `docs/features/license-intake.md` §5 step 3 still describes the old trigger of the case dialog; align it with the states table (`case_decision_required`).
- #96 `web/src/lib/license-intake.test.ts`: two fixtures use a made-up `ConfirmResult` shape hidden by `as never`; build them from the real shape.

## Backend

- `fix/backend-demo-robots` `api/robots.py`: no route lists the cases waiting for the caller's robot run; the operator searches «الحالات». Add `GET /robot-tasks` (tasks with `can_run_robot`) after the demo.
