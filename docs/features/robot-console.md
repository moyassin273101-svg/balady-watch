# Robot console (MVP, one device)

**Status:** backend. The console program on the robot PC and the admin screen are not built.
**Design:** `docs/rpa/OPERATOR_CONSOLE.md`. This MVP builds on the existing robot runs and
does not wait for the v5 stages.

## Purpose
The «تشغيل الروبوت» button already makes a robot run `ready`. Before this PR someone had to
start the UiPath process by hand. Now a console on the robot PC listens for its tenant's ready
runs, reserves one and starts the process. The process then reports through the existing
`/rpa/runs/{id}/steps|files|result` callbacks.

## Roles
- `robot_console` («جهاز الروبوت»): `rpa_console:listen` and `rpa_console:report` only. No
  case, branch or asset read. One Keycloak user per device; the device's row in
  `robot_consoles` is made on its first call.
- People keep their roles. The console role never starts a run on its own: a person presses
  the button first.

## Endpoints
| Route | Guard | What |
|---|---|---|
| `GET /api/v1/rpa/console/config` | `rpa_console:listen` (global) | allowed process names (`RPA_CONSOLE_PROCESSES`), heartbeat and start seconds |
| `GET /api/v1/rpa/console/stream` | `rpa_console:listen` | SSE `run_ready` `{run_id, action}` for each ready, unreserved run of an allowed process in the caller's tenant; ping every 15 s; ends at the token's expiry (reconnect, the runs still ready come again) |
| `POST /api/v1/rpa/console/runs/{run_id}/reserve` | `rpa_console:report` | atomic (one conditional UPDATE): one device, once; 409 when reserved or not ready, 403 when the process is not allowed, 404 for another tenant's run. Returns the run's launch block (its own callback token, once) |
| `POST /api/v1/rpa/console/heartbeat` | `rpa_console:report` | `{run_id?}`; busy or idle; 404 for a run this device did not reserve |

## Data
- `robot_consoles` (migration 0030): tenant, user, state (idle / busy / offline),
  last_seen_at.
- `robot_runs.console_id`, `reserved_at`, `reservations`.
- `alerts`: kind `robot_console`, topic `start:<run>:<n>` or `offline:<console>:<time>`;
  one per topic (partial unique index); `topic` widened to 64.

## Timeouts and alerts
- A reservation without a first callback within `RPA_CONSOLE_START_SECONDS` (120) is
  released: the run is `ready` again and its tokens are void. Audited
  (`robot_run.release`, START_LOST), with a critical alert.
- A device silent for 3 heartbeats (`RPA_CONSOLE_HEARTBEAT_SECONDS`, 30) turns `offline`,
  with a critical alert once.
- Both are applied by `robots.sweep()`. Every robot endpoint calls it, and the worker runs it
  every 5 minutes for every tenant, since a silent device calls nothing.
- **One owner per ready run, first come, in both directions.** For a process in
  `RPA_CONSOLE_PROCESSES` the run button makes the run `ready` with no launch block
  (`launch: null`, no tokens). The first to take it owns it: a console's reserve, or the
  operator's `POST /robot-runs/{id}/launch` from the browser. The other gets 409 («هذا
  التشغيل محجوز بالفعل أو غير جاهز للبدء»). Each claim is one conditional UPDATE. The owner
  of a browser launch may launch again; a released reservation frees the run for either.
- A robot callback locks the run's row before it compares the token, so a release or a new
  reservation never interleaves with a callback's write.
- The stream sends nothing at or after the token's expiry (checked before each event).
- A ready run whose process a console may start does not fall to the browser tab's
  heartbeat rule; the start timeout (`RPA_START_TIMEOUT_MINUTES`) still expires it.

## Tests
`tests/test_robot_console.py`:
- role scopes; config;
- the ready list and the allow-list;
- reserve twice, one wins; a refused process, audited;
- another tenant 404; heartbeat 404 for a run not reserved;
- released after the timeout with one alert; a silent device alerts once;
- the first callback starts the run; a console's ready run does not fail without a tab;
- the button gives a console's run no tokens; a launched run cannot be reserved and a
  reserved run cannot be launched; the callback lookup locks the row;
- the stream sends nothing after the deadline; a console made by a refused reserve still
  goes offline.

Plus the route x role matrix and the migration downgrade refusal.

## Security notes
- The process allow-list comes from server config, never from a request.
- No `bwr_` token is involved. The launch block carries only the reserved run's callback
  token, stored as SHA-256.
- The tenant comes from the device user. Another tenant's run is 404.

## Limits (not in the MVP)
- Not built: the Balady session batching, Nafath waiting, tenant pauses, several devices'
  priority, console revoke / activate and the admin screen (OPERATOR_CONSOLE.md M23–M31).
