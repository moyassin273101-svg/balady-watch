# Review backlog

Minor and nit review findings parked until after the management demo (owner, 2026-12-15:
one non-Claude round per PR unless it finds a blocker or major; minors and nits wait here).
One line per finding: PR, file, what, suggested fix. Remove a line when its fix merges.

## Web

- #96 `web/src/app/assets/upload/use-license-upload.ts`: the hook wiring of "saved result on reopen" and "404 or `draft_expired` clears the address" has no test. Move both rules into pure helpers in `lib/license-intake.ts` and test them.
- #96 `docs/features/license-intake.md`: the 2026-12-15 browser-check bullet sits under the 2026-12-14 heading, and "Last updated" still says 2026-12-14.
- #96 `docs/features/license-intake.md` §5 step 3 still describes the old trigger of the case dialog; align it with the states table (`case_decision_required`).
- #96 `web/src/lib/license-intake.test.ts`: two fixtures use a made-up `ConfirmResult` shape hidden by `as never`; build them from the real shape.

## Backend and docs

- #91 `docs/REVIEW_CHECKLIST.md` §6.1: [minor] "web outputs are checked here until the stale-schema test lands" is stale; `generated.test.ts` checks the Zod output in the Web job. Reword.
- #91 `.claude/skills/api-change/SKILL.md`, `docs/API_CONTRACT_P2.md`: two lines still past the ~100-character wrap. Rewrap.
- #91 `docs/CODE_RULES.md`, `.claude/skills/web-commands/SKILL.md`, `docs/REVIEW_CHECKLIST.md`, `docs/COMMANDS.md`: "once `web/` has `gen:zod`" is stale (`gen:zod` is on main). Drop the condition.
- #91 `docs/DEPENDENCIES.md`: no place to record a comparison that ends with no package chosen. Add one.
- #91 `docs/COMMANDS.md`: the audit pointer sits inside the PowerShell block. Move it out.
- #91 `docs/DECISIONS.md`: names CodeRabbit, which `docs/REVIEW_GATE.md` does not list. Align the two.
- `fix/backend-demo-robots` `api/robots.py`: no route lists the cases waiting for the caller's robot run; the operator searches «الحالات». Add `GET /robot-tasks` (tasks with `can_run_robot`) after the demo.

## #99 CodeRabbit findings, not fixed yet

Fix after the demo and **before any real import with more than one user** (owner, 2026-12-15).

- #99 `app/services/master_import.py:176`: [major] the master sheet commit compares action classes only (`_essence`). Compare the original values that will be overwritten and the ids of the licenses that will be archived; answer 409 `import_changed`.
- #99 `app/services/master_import.py:231`, `app/services/branches.py:107`: [major] the region permission is computed from the snapshot taken when the request starts. Recompute it after the locks are taken, in the master sheet commit and in the branch PATCH (CWE-863/367).
- #99 `api/schemas_branches.py:29`: [minor] a branch name of spaces only is accepted. Validate after `strip`.
- #99 `app/services/branches.py:96`: [minor] an `IntegrityError` on `uq_branches_tenant_id_code` answers 500. Answer 409 `branch_code_taken`.
- #99 `alembic/versions/0021_branch_management.py`: [minor] the downgrade counts a JSON `null` as attributes.
- #99 `api/branches.py` (`GET /branches/details`): [minor] the asset and case filters need to show closed branches; the upload tool stays on active branches only.
- #99 `app/services/import_file.py:131`: [minor] CodeRabbit's note on this line (see the PR thread).
- #99 `app/services/master_sheet.py:98`: [minor] the order of the checks.
- #99 `tests/test_master_import.py`: [minor] no audit test for the master sheet preview.
