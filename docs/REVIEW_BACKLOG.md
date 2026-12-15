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
- `feat/backend-dashboard` (dashboard API PR) `tests/load/`: no k6 scenario for `GET /dashboard/licenses` and `/dashboard/actions` (the query count is pinned by a test). Add one and record p95.
