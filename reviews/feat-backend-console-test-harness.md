# Review: feat/backend-console-test-harness

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free; after coderabbit-cli: exited with code 1: coderabbit error: Review failed: Reviews are not available on this organization's usage-based plan right now. | Previous local review has no stored findings.) - origin/main...629ba5780b39 on 2026-12-27 17:50._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/console_harness.py:47 — rule 1.2: `NO_TASK_AR` is raised by `_pick` for two different situations: no open robot step exists for the process/branch, and a matching step is skipped only because it already has a run in flight (line 119–125; the new test at tests/test_console_harness.py:132–134 hits exactly this after one successful run). In the second case the message is wrong and its hint, `حمّل بيانات العرض (python cli.py demo-seed --yes)`, rebuilds the local database (app/services/demo.py `reset_schema`), discarding the ready run and the `robot_console` grant to the device user the harness just made (the doc itself says at docs/features/robot-console-test.md:75–76 to repeat `set-console-operator` after every `demo-seed`). Fix: track whether a matching step was skipped only as busy and raise a separate Arabic message for it (e.g. that the step already has an active run, with its run id), and keep the `demo-seed` hint only for the "no matching step at all" case.

2. **[nit]** cli_console.py:46 — rule 7.2: this new CLI file adds user-facing Arabic strings (lines 46, 48, 71, 73–74, 76–78) but `cli_console.py` is not in `SCANNED` in tests/test_arabic_copy.py:12 (unlike `cli.py` and `cli_demo.py`), so the Modern Standard Arabic gate never checks them. The text itself reads as MSA. Fix: add `"cli_console.py"` to `SCANNED` in the same PR (or when the other `cli_*.py` modules are added).

### Notes
- No API, schema or `web/` change: the diff adds no route, so no `openapi.json` / `api.d.ts` regeneration and no `tests/authz_routes.py` change is owed; the new role grant reuses the existing `robot_console` role in `app/authz.py` (`rpa_console:listen`, `rpa_console:report` only, asserted in tests).
- The refactor of `app/services/demo.py` (`database_target`) is behaviour-preserving; `console-test-run` refuses a non-local database before `ensure_tenant`/`init_db` (asserted: `UPGRADES == []`, and the password is hidden because `database_target` uses `hide_password=True`); `REMOTE` with the dummy password matches the existing pattern in tests/test_demo_seed.py:145 and the tests assert it is never printed.
- Handoff and docs are consistent with the code checked: `docs/features/robot-console-test.md` (roles, refusals, audit actions, process table against `app/portals/adapters/balady.py`, env names against `.env.example`, `RPA_CONSOLE_START_SECONDS` 120 and the critical alert against `robot_console.sweep`), `docs/AUDIT.md` row matches the actions the harness writes (`robot_run.console_test`, `robot_definition.update`, `user.create`, `user_role.grant`), and `docs/COMMANDS.md` / `docs/LAYOUT.md` entries match.
- This PR adds a CLI command that grants a role (`set-console-operator`): per `docs/REVIEW_GATE.md` "Codex reviews still owed" (after 2026-12-22), the PR touches permissions, so a Codex round may be owed before merge — a gate/owner call, not a diff finding.
- File and function sizes are within limits (console_harness.py 174 lines, cli_console.py 79, test file 216; longest function ~30 lines), type hints are on every new signature, and the tests run on in-memory SQLite with no network and no machine clock (`utc_now()` only).

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...21bdaddae242 on 2026-12-28 09:13._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
