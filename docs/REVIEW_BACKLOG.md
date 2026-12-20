# Review backlog

Minor and nit review findings parked until after the management demo (owner, 2026-12-15:
one non-Claude round per PR unless it finds a blocker or major; minors and nits wait here).
One line per finding: PR, file, what, suggested fix. Remove a line when its fix merges.
The one-round rule has one exception: a commit that touches code (anything outside `reviews/`)
after a clean round still needs a new round before it is pushed (`scripts/review_gate.py`).

## Web

- #96 `web/src/app/assets/upload/use-license-upload.ts`: the hook wiring of "saved result on reopen" and "404 or `draft_expired` clears the address" has no test. Move both rules into pure helpers in `lib/license-intake.ts` and test them.
- #96 `docs/features/license-intake.md`: the 2026-12-15 browser-check bullet sits under the 2026-12-14 heading, and "Last updated" still says 2026-12-14.
- #96 `docs/features/license-intake.md` §5 step 3 still describes the old trigger of the case dialog; align it with the states table (`case_decision_required`).
- #96 `web/src/lib/license-intake.test.ts`: two fixtures use a made-up `ConfirmResult` shape hidden by `as never`; build them from the real shape.
- #98 `web/src/components/audit/audit-filters.tsx`: a «من» date after «إلى» is not refused (the table is just empty). Refuse or swap.
- #98 `web/src/lib/audit-log.ts` `fieldChanges`: the text `"1"` and the number `1` show as unchanged. Compare the JSON, not the display text.
- #98 `web/src/app/audit/audit-log-page.tsx`: after a reload a chosen user or action can drop out of its list while the filter stays. Keep the chosen value in the choices.
- #104 `web/src/components/dashboard/action-list.tsx:31`: a `waiting_on_person` task with no `due_at` shows the license's days left; show «بدون موعد محدد» (opencode).
- #104 `web/src/app/dashboard/license-dashboard.tsx:40`, `web/src/components/dashboard/action-list.tsx:99`: the load keys carry no user identity; use `scopeKey(user)` as the branches screens do (opencode).
- #104 `docs/features/README.md` (backend row of the dashboard API) and `docs/features/license-dashboard-api.md` (Status, §5): still say the web runs on the interim source; for the backend session (opencode).
- #104 `web/src/components/dashboard/action-list.tsx:110`: a later page that comes back empty (the list shrank) shows only the pager; clamp the page or show the empty text (opencode, nit).
- #105 `web/src/lib/branch-profile.ts` (`masterField`): `.trim()` on an attribute value that is not a string. Not reachable: the generated schema (`z.record(z.string(), z.string())`) refuses such an answer before it reaches the screen (Gemini).
- `web/src/app/branches/import/`: the master import screens are near copies of `web/src/app/assets/import/` (upload, preview, commit); share them after the demo (opencode, note).

## Backend and docs

- #91 `docs/REVIEW_CHECKLIST.md` §6.1: [minor] "web outputs are checked here until the stale-schema test lands" is stale; `generated.test.ts` checks the Zod output in the Web job. Reword.
- #91 `.claude/skills/api-change/SKILL.md`, `docs/API_CONTRACT_P2.md`: two lines still past the ~100-character wrap. Rewrap.
- #91 `docs/CODE_RULES.md`, `.claude/skills/web-commands/SKILL.md`, `docs/REVIEW_CHECKLIST.md`, `docs/COMMANDS.md`: "once `web/` has `gen:zod`" is stale (`gen:zod` is on main). Drop the condition.
- #91 `docs/DEPENDENCIES.md`: no place to record a comparison that ends with no package chosen. Add one.
- #91 `docs/COMMANDS.md`: the audit pointer sits inside the PowerShell block. Move it out.
- #91 `docs/DECISIONS.md`: names CodeRabbit, which `docs/REVIEW_GATE.md` does not list. Align the two.
- `feat/backend-dashboard` (dashboard API PR) `tests/load/`: no k6 scenario for `GET /dashboard/licenses` and `/dashboard/actions` (the query count is pinned by a test). Add one and record p95.
- `feat/backend-dashboard` `docs/CODE_RULES.md` "File size": the must-not-grow list still names `api/schemas.py`, which is under 300 lines (217); the list may be stale. Check every file on it and drop the ones under the limit.
- `fix/backend-demo-robots` `api/robots.py`: no route lists the cases waiting for the caller's robot run; the operator searches «الحالات». Add `GET /robot-tasks` (tasks with `can_run_robot`) after the demo.
- `feat/backend-import-hardening` `app/services/branches.py` `create`: a code conflict rolls back the caller's whole transaction (both callers roll back anyway). Use a savepoint, or say so in the docstring.
- `feat/backend-import-hardening` `app/services/master_import.py` `_replaced_ids`: runs `supersede.plan` again after `_license_action`; return the plan's asset ids from it instead (two queries less per superseded license).
- `feat/backend-renewal-submit-first` (owner 2026-12-17): remove the old status `renewing` (`app/services/checks.py` daily check, `seed.py`, the Streamlit labels, `LicenseStatus`) after the demo; `in_renewal` replaces it.
- `feat/backend-renewal-submit-first` (owner 2026-12-19): a renewal without a readable new expiry should not close: a person's task "تحديث تاريخ الانتهاء يدويًا" with the downloaded document, the asset stays in_renewal, the person enters the date (validated, audited), the asset becomes active and the case closes. Today: `expiry_missing` (restore + critical alert + no new renewal case until the date is updated).
- #111 round 2 [minor] `app/services/robot_guards.py` `next_definition`: the dependency blockers are checked before `needs_status_check`, so after a submit run with an unknown outcome blocked dependencies also refuse the status-check gate run. Check the gate first.
- #111 round 2 [minor] `app/services/renewal_status.py` `_last_run_id`: on a hand-close it takes the task's latest `done` run, which may be the `check_status` gate run; take the step's own robot run.
- #111 round 2 [minor] `app/services/action_list.py` rank 0 `expiry_not_updated`: with a running suspension / cancellation case the target becomes that case; force `target` to the asset for this reason.
- #111 round 2 [minor] `web/` lines edited by the backend under the owner's exception (PR #111 "Web changes (owner exception)"): the frontend session reviews them, and adds Arabic labels in `audit.actions` for `asset.in_renewal`, `asset.renewal_ended`, `asset.expiry_not_updated`, `asset.expiry_updated`.
- #111 CI (owner 2026-12-19) [closed by `fix/backend-today`]: tests took "today" from `date.today()` (the machine's date) while the app uses Riyadh's, so `test_api`, `test_asset_versions` and `test_demo_driver` failed on every branch from 21:00 to 24:00 UTC. Tests now take `riyadh_today()` or pin the date; ruff `DTZ003`/`DTZ005`/`DTZ011` refuses `datetime.utcnow()`, `datetime.now()` without tz and `date.today()`.
- #118 (owner 2026-12-20): `tests/test_authz_scope.py` fixture `world` takes its objects from the demo seed (a robot run of JBL-003, a case the demo drives to closed), so a change of the demo or of the v3 step order breaks 36 scope tests that are not about either. The fixture should create its own cases, tasks and robot run.
- `feat/backend-renewal-submit-first` (owner 2026-12-17): add a check constraint on `assets.status` (`ASSET_STATUSES`) after the demo; check existing databases for other values first.

## #99 CodeRabbit findings, not fixed yet

The two majors and the two quick minors are fixed in `feat/backend-import-hardening`. The rest: after the demo and **before any real import with more than one user** (owner, 2026-12-15).

- #99 `alembic/versions/0021_branch_management.py`: [minor] the downgrade counts a JSON `null` as attributes.
- #99 `api/branches.py` (`GET /branches/details`): [minor] the asset and case filters need to show closed branches; the upload tool stays on active branches only.
- #99 `app/services/import_file.py:131`: [minor] CodeRabbit's note on this line (see the PR thread).
- #99 `app/services/master_sheet.py:98`: [minor] the order of the checks.
- #99 `tests/test_master_import.py`: [minor] no audit test for the master sheet preview.
