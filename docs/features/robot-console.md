# Robot console (MVP, one device)

**Status:** backend and the console page (`/robot-console`, web). The admin screen is not built.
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
| `POST /api/v1/rpa/console/heartbeat` | `rpa_console:report` | `{run_id?}` → `{state, last_seen_at, stop_run, ended_reason}`; busy or idle; 404 for a run this device did not reserve. `stop_run: true` tells the device to stop the process of the run it reported (see "The stop signal") |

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
  operator's `POST /robot-runs/{id}/launch` from the browser. The other gets 409: a console's
  reserve after a browser launch «هذا التشغيل محجوز بالفعل أو غير جاهز للبدء», a browser
  launch after a console's reserve `code: run_already_live`. Each claim is one conditional UPDATE. A released
  reservation frees the run for either. A launched run is never launched again, by its
  owner either (since 2026-12-30): 409 `code: run_already_live`, so a second tab cannot
  start the same process beside the first (`robot_guards.launch_refusal`,
  `tests/test_robot_duplicate_launch.py`).
- A robot callback locks the run's row before it compares the token, so a release or a new
  reservation never interleaves with a callback's write.
- The stream sends nothing at or after the token's expiry (checked before each event).
- A ready run whose process a console may start does not fall to the browser tab's
  heartbeat rule; the start timeout (`RPA_START_TIMEOUT_MINUTES`) still expires it.

## The stop signal (`stop_run`)
- The heartbeat's answer carries `stop_run` for the `run_id` the device reported. It is
  `true` once that run, still held by this device, ended without the robot's success:
  `cancelled` (a person cancelled it), `failed` or `expired` (a timeout of the sweep). It
  asks the device to stop the run's UiPath process and then beat as idle.
- The console page acts on it: "Web: the console page", **On `stop_run`**.
- It is `false` when the device is idle, while the run is `ready` or `running`, and after
  `done` (the process ended on its own).
- Only the device's own run in its tenant is looked at: another device's or another tenant's
  run stays 404, and so does a reservation the start timeout released.
- The beat moves `last_heartbeat_at` only while the run is `ready` or `running`; a finished
  run's (also a `done` one's) stays.
- A person cancels a run with `POST /api/v1/robot-runs/{run_id}/cancel` (`robots:read`, then
  the account's robot operator or `robots:cancel_any`) while it is `queued`, `ready` or
  `running`. A cancelled `running` run is the case the signal is for: the run is
  `cancelled` at once (audited `robot_run.cancel`), the account goes to the next queued run,
  and the device's next beat answers `stop_run: true`. `failed` covers a running run the
  sweep timed out.
- A late callback of the cancelled run (step, file or result) is refused with 409 and
  changes nothing: the run stays `cancelled`, no step, document or result is stored.
- The robot may have reached the portal before it stopped. After a cancelled
  `submit_renewal` the next run of the step is `check_status` (no blind re-submission,
  `app/services/robot_guards.py`).
- **The account is released at once** (architect decision 2026-12-28, `docs/DECISIONS.md`):
  until the device stops the process (the console page does, on `stop_run`), the UiPath
  process goes on while the account is already free for the next run, as after `TAB_CLOSED`
  and the timeouts. With one robot PC the console reserves nothing while its own process
  runs, so an overlap needs a second trigger (a browser launch, a second device). Holding
  the account until the device confirms the stop is deferred to a separate PR (the web
  reads `stop_run` since #169).

## Why the run is over (`ended_reason`, the tab's `code`)
The device that runs a robot is told why its run is over, so it stops the process on a
cancellation and leaves it on a normal finish (`app/services/robot_errors.py`
`ENDED_REASONS`; asked by the web in #171).

| Run status | Console heartbeat `ended_reason` | `stop_run` | Tab heartbeat `POST /api/v1/robot-runs/{run_id}/heartbeat` |
|---|---|---|---|
| idle (no `run_id`) | `null` | false | not applicable |
| `ready` and launched, `running` | `null` | false | 204 |
| `queued`, or `ready` and not launched | `null` | false | 409, no code (not over) |
| `cancelled` | `cancelled` | true | 409 `code: run_cancelled` |
| `done` | `completed` | false | 409 `code: run_completed` |
| `failed` | `failed` | true | 409 `code: run_failed` |
| `expired` | `expired` | true | 409 `code: run_expired` |

- `stop_run` is unchanged; `ended_reason` only adds the reason (`ConsoleState`, additive).
- **A run a browser launched** («تشغيل على جهازي») is held by no console: its tab learns the
  reason from its own heartbeat's 409. `run_cancelled` is the case of a run cancelled from
  another browser (a manager with `robots:cancel_any`): the tab should stop the robot it
  started. Web: the tab does so since `feat/web-consume-cancel-reason` (`robot-session.ts`;
  `docs/features/case-detail.md` §8); the other codes only stop its heartbeat.
- The 409 keeps its Arabic `detail` and the `X-Run-Id` header. A run that is not over
  (`queued`, or `ready` and not launched) answers 409 without a code.
- Who learns it: the tab heartbeat still needs `robots:run` and the account's robot
  operator (403 otherwise, no code); another tenant's run is 404; a console sees only the
  run it holds (404 otherwise).

## Tests
`tests/test_robot_ended_reason.py`: every final status has a reason and a code; a run
cancelled from another browser → the launching tab's beat is 409 `run_cancelled` (with
`X-Run-Id`); a completed run → `run_completed`; each final status at the service; a queued
run → no code; 401 / 403 / another tenant 404 carry no code; the console beat's
`ended_reason` for idle, live, cancelled, done, failed and expired, with `stop_run` as
before; another console → 404.

`tests/test_robot_console_stop.py`: a cancelled run its device holds → `stop_run` true; a
timed-out (failed) run → true; idle, reserved, running and done → false; a finished run's
heartbeat time is not moved; another device's
and another tenant's cancelled run → 404; no console role → 401 / 403.

`tests/test_robot_cancel_running.py`: cancel a running run → `cancelled`, audited, the
next queued run `ready`; a manager (`robots:cancel_any`) may, a viewer gets 403, no token
401; a late step or result → 409 and the run stays `cancelled`; a finished run → 409; the
next run after a cancelled submission is `check_status`; another tenant → 404; the
device's beat → `stop_run` true, another device's → 404 (service and routes).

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

## Web: the console page (`/robot-console`)
Opened on the robot PC by its `robot_console` user (page guard and menu link:
`rpa_console:listen`, `web/src/lib/page-permissions.ts`; the API still decides).

- **Files:** `web/src/lib/robot-console.ts` (the logic, no React), `robot-console-state.ts`
  (types, limits, `isAllowedLaunch`), `robot-console-api.ts` (the four calls),
  `event-stream.ts` (the SSE client, shared with the case stream), `robot-js.ts`
  (`startWithRobotJs`), `web/src/hooks/use-robot-console.ts`,
  `web/src/components/robot-console/`, `web/src/app/robot-console/page.tsx`.
- **On load:** `GET /config`, then one idle heartbeat, the stream, and a Robot JS check
  (`init()` + `getProcesses()`, `@uipath/robot` 1.3.3, telemetry off).
- **On `run_ready`:** the event is data and names a run id only (anything else in it is
  dropped). The page queues it, and when the PC is free calls `reserve`. It starts the
  process the reservation names through Robot JS (`createJob` + `startJob`), and only if
  that name is in the config's list and the provider is `uipath`. The launch block goes to
  Robot JS and is never kept in the page's state or logged.
- **One process at a time:** nothing is reserved while a job runs. `startJob`'s promise
  ends the job for the page (finished, or faulted / stopped). The job is remembered while
  the tab lives, also when the user moves to another page and back.
- **On `stop_run`:** a heartbeat whose answer has `stop_run: true`, or
  `ended_reason: "cancelled"` (the platform sends both for a cancelled run; either is the
  same single stop, `robot-console-api.ts`), for the run the page
  shows (an answer about an older run is dropped) stops that run's process through Robot JS:
  `UiPathRobot.stopProcess(process)`, which in `@uipath/robot` 1.3.3 stops **by process, not
  by job**, so `robot-js.ts` keeps the `RobotProcess` of each process it started, by name,
  until its jobs ended. Once the robot takes the stop the page records the run as «أُوقفت»,
  shows why (`error.stopped`) and beats as idle; the next run starts when the stopped job
  ends, or after 10 s (`STOP_SETTLE_MS`) if Robot JS never ends it. The job's own end adds no
  second record.
  - Asked once per run: a beat that says stop again, or after the device is idle, changes
    nothing; `robot-js.ts` sends one request at a time and none after the robot took one.
  - If the robot does not take the stop (an error, or no answer in 20 s) the PC stays busy,
    the page says so (`error.stopFailed`) and asks again every 10 s (`STOP_RETRY_MS`) by
    itself, whatever later heartbeats answer (also a 404), until the robot takes it or the
    job ends. An answer that came after the 20 s is not lost: the next try gets it.
  - A job that ends while its stop waits is recorded when the stop answers: «انتهت» if it
    ended well, «أُوقفت» if the robot took the stop, «انتهت بخطأ» otherwise; no further stop
    is sent for it.
  - The SDK's answer or error to a stop is never logged.
- **Reserve answers:** 409 and 404 drop the run silently (someone else has it). 403 shows
  the API's message and the run is not asked for again. A network error, 429 or 5xx is tried
  3 times, 5 s apart, then shown.
- **Start failures** (Robot JS missing, the process not published on the PC, a refused
  name): shown in the error area; the run is left to the server's start timeout, and this
  device does not reserve it again until «إعادة الفحص» (in the setup steps, and in the
  allowed-processes card whenever Robot JS answers).
- **Robot JS does not answer** (it may wait for the operator's consent): a check gives up
  after 20 s and a start after `start_seconds`; the page shows «لم يُجب روبوت UiPath…» with
  the setup steps and «إعادة الفحص», and reserves nothing.
- **A start without an answer is followed by its run.** After the time limit the page
  remembers that run's start as unanswered: it says so («لم يُجب روبوت UiPath بعدُ عن طلب بدء
  التشغيل رقم …») and starts nothing else, also when «إعادة الفحص» passes meanwhile. When
  the late answer comes, a started job becomes the running process of that run and is
  followed to its end (history, the device freed then); an answer that nothing started
  lets the next run be taken. A late answer also shows that Robot JS is reachable again:
  the page checks it at once, so the heartbeats resume without «إعادة الفحص». Every started
  job is tracked by its run id until it ends.
- **One run in flight:** while a run is being reserved or started nothing else is reserved,
  also across a reconnect or leaving and reopening the page; a `run_ready` for that run is
  ignored. A reserve gives up after 30 s. If the page was left before the reserve came back,
  nothing is started.
- **Heartbeat:** one idle beat when the config loads, whatever Robot JS says: it makes the
  device known to the platform (its `robot_consoles` row), so a PC whose robot was never
  reached is reported offline too. Then every `heartbeat_seconds`, with `run_id` while a job
  runs. A 404 for the run (the server released it) is shown, and the page beats as idle from
  then on. **No further heartbeat and no reserve while Robot JS does not reach the robot**,
  so the platform's offline alert tells people the device cannot work.

| State | What the operator sees |
|---|---|
| Loading | «جارٍ تحميل إعدادات الكونسول…» |
| Config failed | the API's Arabic message with «إعادة المحاولة» (403: the shared no-permission state) |
| Listening | «متصل: يستمع للتشغيلات الجاهزة» |
| Offline | «غير متصل: تُعاد محاولة الاتصال تلقائيًا» after 5 s without the stream (the server ends it at the token's expiry; a quick reconnect is not shown); a stream refused for good shows the message and «إعادة الاتصال» |
| Checking Robot JS | «لا توجد عملية جارية. يجري فحص اتصال Robot JS بروبوت UiPath.» |
| Robot JS missing / refused / no answer | numbered setup steps (Assistant, the Robot JavaScript add-on, the consent, the processes) and «إعادة الفحص» |
| No allowed process | «لم تُحدَّد لهذا الجهاز أي عملية مسموح بها…» |
| Running | the process name, the run number, the start time; waiting runs counted |
| Empty history | «لم تبدأ أي عملية منذ فتح هذه الصفحة.» |
| Error | one `role="alert"` area with the last problem and «إخفاء» |

Accessibility: one `role="status"` sentence announces a change of the connection or of the
running process; errors are `role="alert"`; every control is a button; the running row has
`aria-current`, the menu link `aria-current="page"`.

Tests (vitest, mock API and mock Robot JS): `robot-console.test.ts` (reserve on ready, one
at a time, the allow-list, 409 / 403 / retries, Robot JS missing, heartbeat, released run,
offline delay, no token in the state, one beat on load), `robot-console-inflight.test.ts`
(one run in flight across a reconnect, Robot JS that does not answer, an unanswered start
followed by its run; shared fake platform: `robot-console.fixture.ts`),
`robot-console-stop.test.ts` (`stop_run`: stopped once, idle, the next run after the job
ended or the settle time, a repeated or late stop, an answer about an older run, a stop the
robot does not take or takes late, a 404 meanwhile, a job that ends while its stop waits), `robot-console-api.test.ts`, `robot-js.test.ts`
(also `stopCurrentProcess`), `robot-cancel.test.ts` (the confirm in front of «إلغاء
التشغيل»), `nav.test.ts`.

«إلغاء التشغيل» on a run's card (the case page) is shown whenever the run's `can_cancel`
is true (queued, ready or running) and first opens a confirm dialog: the run is cancelled
on the platform, the robot may not stop at once, and the portal action may be left
half-done. Only the dialog's «تأكيد الإلغاء» calls `POST /robot-runs/{id}/cancel`
(`lib/robot-cancel.ts`). What then stops the robot: the console, for a run it holds (with
its next heartbeat; it can fail); the tab itself, for a run it launched with «تشغيل على
جهازي» and cancels (`lib/robot-launch.ts` `cancelRunFromCard`); nothing, for a
browser-launched run cancelled from another browser (`docs/features/case-detail.md` §8).

Web limits:
- The event has no process name, so the allow-list is applied to the reservation's launch
  block, after `reserve`. A refused start cannot be given back: there is no release route,
  the start timeout frees it.
- Leaving the page while a job runs stops the heartbeats, so the platform may report the
  device offline although the job goes on; they resume, with the run, on return.
- A start that never answers at all keeps the page from starting anything until it is
  reloaded (the page says which run it waits for). A reload forgets it.
- A reserve that comes back after the page was left, or after its 30 s limit, starts
  nothing; the run stays reserved until the server's start timeout releases it, with its
  `START_LOST` alert.
- A job that never ends keeps the page busy. A reload forgets a running job (the page may
  then start the next run while the first still runs). No stop after a maximum run time.
- The stop reaches the device with a heartbeat: up to `heartbeat_seconds` after the cancel,
  and not at all while the console page is closed (no beats). It stops the process the tab
  started, so a reload, which forgets the job, also loses the stop.
- The stop is by process name, the only key Robot JS has: two jobs of the same process
  started from one tab (the console, then «تشغيل على جهازي» on a case page in that tab)
  could not be told apart. `robot-js.ts` therefore runs one job of a process at a time in
  the tab: a start is refused (`busy`) while a start or a stop of the process is in flight,
  or while its job runs and the robot has not taken a stop for it, so a stop request cannot
  reach a job started after it was sent. The console itself runs one job at a time; a run
  it reserves while the tab already runs that process elsewhere is skipped (`error.busy`,
  like a process that is not published) and later runs are still taken.
  The same holds among the tabs of one browser (2026-12-30): the tab that starts a process
  holds a Web Lock named after it until the job ends or the robot took its stop
  (`lib/robot-process-lock.ts`), so a run
  the console reserves while another tab runs its process is skipped with `error.busy` too.
- Whether Robot JS settles `startJob`'s promise after `stopProcess` is not known yet: if it
  does not, the next run starts 10 s after the robot took the stop, and that start may fail
  if the robot is still closing the stopped job (the run is then skipped with its error).
- Not tried on a robot PC yet (OPERATOR_CONSOLE.md §9): the consent prompt, a locked screen,
  and `stopProcess` on a real job.

## Security notes
- The process allow-list comes from server config, never from a request.
- No `bwr_` token is involved. The launch block carries only the reserved run's callback
  token, stored as SHA-256.
- The tenant comes from the device user. Another tenant's run is 404.

## Limits (not in the MVP)
- Not built: the Balady session batching, Nafath waiting, tenant pauses, several devices'
  priority, console revoke / activate and the admin screen (OPERATOR_CONSOLE.md M23–M31).
