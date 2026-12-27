# Robot console: local end-to-end test (runbook)

**Status:** development harness (two CLI commands). No API, schema or web change.
**Feature under test:** [`robot-console.md`](robot-console.md) (backend and `/robot-console`).
**Code:** `app/services/console_harness.py`, `cli_console.py`; tests `tests/test_console_harness.py`.

## Purpose
Exercise the robot console on one machine: a device user signs in to `/robot-console`, a
ready run appears, the page reserves it and starts the UiPath process through Robot JS, and
the process reports through the existing callbacks. The harness only removes the manual
setup: it grants the device its role and makes one ready run. It adds no shortcut around the
console: the run is made by the run button's own code, and the console's allow-list and
permissions are untouched.

## Which process is the console's
From the Balady adapter (`app/portals/adapters/balady.py`, `ADAPTER.robots`):

| UiPath process (`process_name`) | Mode | Robots (action) | Started by |
|---|---|---|---|
| `Balady_License` | attended | `balady_submit_renewal` (submit_renewal), `balady_check_status` (check_status), `balady_download_license` (download_license), `balady_verify_payment` (verify_payment); `balady_read_nafath` and `balady_attach_documents` are seeded inactive | the «تشغيل الروبوت» button (`robots.request_run`; `verify_payment`: the agent, `agent_checks.request_agent_run`), then the console or the operator's browser |
| `Masar_Clearance` | batch | `masar_open_request`, `masar_read_reply` (account `masar_main`) | never the button (409 «ينفذ هذه الخطوة روبوت الدفعة اليومية»): the robot pulls its work with a robot-client token ([`masar-batch.md`](masar-batch.md)) |

One published process serves every Balady action: the action is inside the launch block
(`input_arguments.in_BW_Input`), not in the process name. So the console value is:

```
RPA_CONSOLE_PROCESSES=Balady_License
```

How the name is matched (`app/services/robot_console.py`): `settings()` splits the variable
on commas and trims each name; a run is the console's when its robot definition's
`uipath_process_name` is **exactly** one of them (case-sensitive) and its provider is
`uipath`. The same list filters the stream (`ready_runs`) and guards `reserve` (403). The
launch block's `process_name` is that same column, and the page starts the process of that
name in UiPath Assistant, so three names must be equal: the variable, the robot definition
(an admin can change it: `PATCH /api/v1/admin/robot-definitions/{key}`) and the process as
published. Listing `Masar_Clearance` changes nothing: no run button run exists for it.

## Commands
```powershell
python cli.py set-console-operator robot.pc1@deraah.test [--tenant deraah]
python cli.py console-test-run --process Balady_License [--tenant deraah] [--branch HAS-002] [--switch-provider]
```
- `set-console-operator EMAIL`: creates the platform user if needed and grants the global
  `robot_console` role (`rpa_console:listen`, `rpa_console:report`, nothing else). Audited as
  `cli` (`user.create`, `user_role.grant`). Running it twice changes nothing. Not guarded:
  it is the normal way to enrol a device.
- `console-test-run`: picks the oldest open robot step whose next robot is an attended robot
  of that process with no run in flight, and calls `robots.request_run` as the account's
  robot operator. Prints the run id and the `RPA_CONSOLE_PROCESSES` line. Audited:
  `robot_run.start` (the operator, as the button writes it) and `robot_run.console_test`
  (`cli`). `--switch-provider` moves that step's robot definition from `mock` to `uipath`
  (audited `robot_definition.update`); without it a mock robot is refused.

Both commands bring the schema up to date first (`init_db`), as `set-robot-operator` does;
`console-test-run` only after its local check passed.

`console-test-run` refuses, changing nothing, when:
- `APP_ENV` is not `development`, `local` or `test` (`app.runtime.is_local`);
- the database is not local: a SQLite file, or a server on `127.0.0.1` / `localhost` with no
  host override (the demo seed's check, `app.services.demo.database_target`);
- the process is not in `RPA_CONSOLE_PROCESSES` (it prints the line to add);
- no open robot step fits (the message says so), the only fitting step already has a run in
  flight (the message names the run), or the account has no robot operator.

## Runbook (everything on the robot PC)
1. `.env`: `APP_ENV=development`, `DATABASE_URL` on `127.0.0.1`, `RPA_PROVIDER_DEFAULT=mock`
   (the demo seed needs the mock robot), `RPA_CONSOLE_PROCESSES=Balady_License`,
   `RPA_CALLBACK_BASE_URL=http://127.0.0.1:8000`. `web/.env.local` as in skill `demo-setup`.
2. Infra and demo data (skill `demo-setup`): `scripts/infra.ps1 up`, `python cli.py
   demo-users --yes`, `python cli.py demo-seed --yes`. The seed leaves HAS-002 and RYD-003
   at «الدخول وتقديم طلب التجديد» with `robot.operator@deraah.test` as the operator.
3. The device user. In the local Keycloak admin console (`http://localhost:8180`, realm
   `deraah`) add the user `robot.pc1@deraah.test` with that email, «Email verified» on and a
   password (it is not in the realm import). Then
   `python cli.py set-console-operator robot.pc1@deraah.test`. Repeat this command after
   every `demo-seed`: the seed rebuilds the database.
4. Three terminals: `uvicorn api.main:app`, `python cli.py worker`, and
   `cd web; pnpm run build; pnpm run start`.
5. UiPath Assistant on the same PC: signed in, the robot connected as **Attended**, the
   process `Balady_License` installed, the Robot JavaScript add-on enabled.
6. Open `http://localhost:3000/robot-console` as `robot.pc1@deraah.test` and allow the page
   in the Assistant's consent prompt. Expected: the connection card says it is listening,
   `Balady_License` is in the allowed processes, and the heartbeat time moves.
7. `python cli.py console-test-run --process Balady_License --branch HAS-002
   --switch-provider` (the flag only the first time for that robot).

## Expected result
- Within a few seconds the page shows the run as the process running now, and the
  Assistant starts `Balady_License` with `in_BW_Input` (action `submit_renewal`).
- Database: the run goes `ready` → reserved (`console_id`, `reserved_at`) → `running` on the
  process's first callback; `robot_consoles` has the device's row (`busy`, then `idle`).
- Audit: `robot_run.start`, `robot_run.console_test`, `robot_run.reserve`, then the run's
  `robot_run.result`.
- The case page (as the licensing manager) shows the run and its steps live.
- If the process never calls back, after `RPA_CONSOLE_START_SECONDS` (120) the run is
  `ready` again with a critical «جهاز الروبوت» alert: the reserve and start worked, the
  UiPath process or its callback URL did not.

## Security notes
- Local only: both the environment and the database host are checked before any read.
- The run is the run button's: same guards (dependency rule, one run per task, the account
  lock), same audit, the operator must already be set on the account.
- The harness never writes `RPA_CONSOLE_PROCESSES` and never grants more than
  `robot_console`; a process that is not allowed is refused, as `reserve` refuses it.
- No token is printed: the run has none until a console reserves it.

## Limits
- The demo's license numbers are invented: on the real portal the process is expected to
  fail after it starts. The test is that it starts and reports.
- After `--switch-provider` that robot stays on `uipath` in the local database, so
  `demo-run` no longer plays that step with the mock robot. `demo-seed` restores it.
- A robot PC that is not the API's machine needs `RPA_CALLBACK_BASE_URL`, the web's API URL
  and Keycloak reachable from it; not covered here.
- The device's Keycloak user is created by hand (step 3).
