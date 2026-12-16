# Review backlog

Minor and nit review findings parked until after the management demo (owner, 2026-12-15:
one non-Claude round per PR unless it finds a blocker or major; minors and nits wait here).
One line per finding: PR, file, what, suggested fix. Remove a line when its fix merges.

## Web

- #96 `web/src/app/assets/upload/use-license-upload.ts`: the hook wiring of "saved result on reopen" and "404 or `draft_expired` clears the address" has no test. Move both rules into pure helpers in `lib/license-intake.ts` and test them.
- #96 `docs/features/license-intake.md`: the 2026-12-15 browser-check bullet sits under the 2026-12-14 heading, and "Last updated" still says 2026-12-14.
- #96 `docs/features/license-intake.md` §5 step 3 still describes the old trigger of the case dialog; align it with the states table (`case_decision_required`).
- #96 `web/src/lib/license-intake.test.ts`: two fixtures use a made-up `ConfirmResult` shape hidden by `as never`; build them from the real shape.
- #97 `docs/features/license-dashboard.md`: «حالات التجديد» counts every case in scope, also suspension and cancellation cases; say so, or count renewal cases only (CodeRabbit).
- #97 `web/src/app/assets/filter-controls.tsx`: the dashboard chip names the band, but the interim list filter is wider (31–60 lists 0–60; «سارية» includes licenses ending today). Say when the list is wider, or show the real window (CodeRabbit).
- #97 `docs/REVIEW_BACKLOG.md`: note the exception to the one-round rule: a code commit after a clean round still needs a new round (`scripts/review_gate.py`) (CodeRabbit).
- #98 `web/src/components/audit/audit-filters.tsx`: a «من» date after «إلى» is not refused (the table is just empty). Refuse or swap.
- #98 `web/src/lib/audit-log.ts` `fieldChanges`: the text `"1"` and the number `1` show as unchanged. Compare the JSON, not the display text.
- #98 `web/src/app/audit/audit-log-page.tsx`: after a reload a chosen user or action can drop out of its list while the filter stays. Keep the chosen value in the choices.
- #100 `web/src/app/branches/branches-page.tsx:22`, `web/src/app/branches/[code]/branch-page.tsx:23`: the load key is only the permission flag (and code); include the user's identity and scope so another sign-in never shows the previous answer (CodeRabbit).
- #100 `web/src/components/branches/branch-table.tsx:28`: codes such as `.` and `..` give broken links (`/branches/.`); encode or refuse them (CodeRabbit).
- #100 `web/src/lib/branch-profile.ts:88`: `BRANCH_CODE` refuses codes the backend accepts (e.g. `A#B`); align it with the backend's rule, encoding the code in links (CodeRabbit).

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
