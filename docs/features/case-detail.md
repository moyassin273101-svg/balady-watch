# Case detail

| | |
|---|---|
| Status | built (backend and web) |
| Last updated | 2026-12-30: second robot launch hardening pass (`fix/web-robot-launch-hardening-2`, tests only, not in a browser): one job of a process among the browser's tabs, the notice after a closed or reloaded tab, the run button that came back on a running job's card, see §8. 2026-12-29: robot launch and stop hardening in the launching tab (`fix/web-robot-launch-hardening`, tests only, not in a browser): a cancelled run keeps its session until the stop is confirmed or given up, see §8. 2026-12-29: the launching tab stops its robot when its heartbeat says the run was cancelled (`run_cancelled`, also from another browser), and a launch error no longer says the run was cancelled when that cancel failed (`feat/web-consume-cancel-reason`, tests only, not in a browser). 2026-12-28: the run card's cancel button follows `can_cancel` (also a running run; `feat/web-cancel-button-running`, not checked in a browser). 2026-12-13: §5 checked against `web/src`, then the four web limits of §8 fixed (`fix/web-case-detail-gaps`) and checked in a browser as `admin` and `procurement` |
| Owners | backend: backend session · web: frontend session |
| Design | `docs/DESIGN.md` §3, §6; `docs/API_CONTRACT_P2.md` (cases, agent steps, robot runs, event stream) |

## 1. Purpose and user story
One renewal case on one page: where it stands, what is waiting on whom, what the agent
decided and what the robot did, updating live.

- As a licensing manager, I open a case and see every step of its template with its state,
  so that I know what blocks the renewal.
- As the person a task is assigned to, I complete or decide it from the case page.
- As the portal account's robot operator, I start the robot for the step that needs it.

Out of scope here: the cases list, "my tasks", and the admin screens.

## 2. Roles
From `app/authz.py` POLICY. Every role is limited to the branches of its grants; `admin` has
`*:*`.

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| `admin` | `*:*` | every case of the tenant | everything below |
| `licensing_manager` | `cases:read`, `robots:read`, `tasks:complete`, `tasks:complete_escalated`, `approvals:decide`, `documents:create`, `robots:cancel_any` | cases in scope | own tasks; an escalated task of the branch; approvals assigned to them; upload evidence |
| `regional_manager`, `finance_approver` | `cases:read`, `robots:read`, `tasks:complete`, `approvals:decide` | cases in scope | tasks and approvals assigned to them |
| `accountant`, `branch_officer` | `cases:read`, `robots:read`, `tasks:complete`, `documents:create` | cases in scope | tasks assigned to them; upload evidence |
| `procurement` | `cases:read`, `robots:read`, `tasks:complete` | cases in scope | tasks assigned to them |
| `viewer` | `cases:read`, `robots:read` | cases in scope | nothing |
| `robot_operator` | `cases:read`, `robots:read`, `robots:run` | cases in scope | start and launch a robot run, only when they are the portal account's operator (`can_run_robot`) |

A user with no role gets 403 on every route of the page.

## 3. API endpoints
All under `/api/v1` (`api/versioning.py`; the unversioned paths are hidden deprecated aliases).

| Method and path | Guard | Request | Response schema | Notes |
|---|---|---|---|---|
| `GET /api/v1/cases/{case_id}` | `require("cases", "read")` | `case_id: DbId` | `CaseDetail` (`api/schemas.py`; extends `CaseItem`, holds `TaskOut[]`, `CaseDocument[]`) | the timeline has every step of the template (`app/services/cases.py` `get_case`) |
| `GET /api/v1/cases/{case_id}/agent-steps` | `require("cases", "read")` | `limit` 1–200 (default 50), `offset` | `list[AgentStepOut]` (`api/schemas_live.py`) | `X-Total-Count` header |
| `GET /api/v1/cases/{case_id}/robot-runs` | `require("cases", "read")` | `case_id: DbId` | `list[RobotRunDetail]` (`api/schemas_robots.py`) | screenshot URLs are presigned and expire; re-fetch to renew |
| `GET /api/v1/cases/{case_id}/events/stream` | `require("cases", "read")` | header `Last-Event-ID` (optional) | SSE; each event is a `CaseStreamEvent` envelope (`api/schemas_live.py`) | closes when the case ends, the token expires, or after `SSE_MAX_SECONDS` |

Actions the page calls (documented with their own features): `POST /tasks/{id}/complete`
(`tasks:complete`), `POST /tasks/{id}/decide` (`approvals:decide`), `POST /documents`
(`documents:create`), `POST /tasks/{id}/robot-run` and `POST /robot-runs/{id}/launch`
(`robots:run`), `POST /robot-runs/{id}/cancel` (`robots:read`, then the service decides).

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | «يجب تسجيل الدخول أولًا» / the invalid-session message (`api/deps.py`) |
| 403 | no role grants the action; suspended account | «غير مسموح لك بتنفيذ هذه العملية» |
| 404 | the case does not exist, **or is outside the caller's branch scope or tenant** | «هذه الحالة غير موجودة» (same text for both, so existence does not leak) |
| 422 | `case_id` not a positive 32-bit integer; bad `limit`, `offset` or `Last-Event-ID` | FastAPI validation |
| 429 | over the limit (below) | Arabic message, `Retry-After` in seconds |
| 503 | the identity provider cannot be reached | `api/deps.py` |

## 4. Data touched
Read only. Tables: `cases`, `tasks`, `template_steps`, `workflow_templates`, `assets`,
`branches`, `regions`, `documents`, `robot_runs`, `robot_run_steps`, `robot_definitions`,
`portal_accounts`, `agent_steps`, `case_events`.

| Read | Scope applied | Audit |
|---|---|---|
| case, timeline, documents | `scoped_case()` in `app/services/cases.py`: `tenant_id` on case, asset and branch, and `Branch.id IN` the caller's `branch_scope()` | none (a read) |
| agent steps | `scoped_case()` first (`app/services/agent_steps.py`) | none |
| event stream | `scoped_case()` on every poll (`app/services/stream.py`); a case that leaves the scope ends the stream | none |
| robot runs | tenant filter, then `principal.can("cases", "read", branch_id)` (`app/services/robot_views.py`) | the read first sweeps overdue runs: a timed-out run is committed and written as `robot_run.timeout` |

A signed-in user's 403 writes `access.denied` (entity `case`); an out-of-scope 404 is
deliberately not audited (`docs/AUDIT.md` "Refused attempts").

## 5. UI screens and states
Checked against `web/src` on 2026-12-13; the robot buttons again on 2026-12-28
(`feat/web-cancel-button-running`, tests only, not in a browser). Route `/cases/[id]`:
`web/src/app/cases/[id]/page.tsx` (an id the API could never hold is `notFound()`, see the
states table), `case-detail-client.tsx` (loading and errors), `case-detail.tsx` (the view). The link «العودة إلى الحالات» is above every state.

Sections, in this order:
- **Header:** asset kind, case state, reference, branch name and code, days-left badge.
- **Timeline «مسار الخطوات»:** every step with its type, its state (مكتملة، الحالية، لم
  تبدأ، متجاوزة، الخطوة التالية), a person and the completion time. The person is «أنجزها
  &lt;name&gt;» for a done step a person completed (`TaskOut.completed_by`), else the assignee's
  name (also when a robot or the system closed the step: `completed_by` null).
  `lib/case-timeline.ts`; feature file `web-polish.md`.
- **Task panel «مهمتك في هذه الحالة»:** only when the signed-in user has a task to act on
  in this case (rules below); otherwise it is not rendered. An email link
  `/cases/{id}#task-{taskId}` scrolls to it.
- **Agent panel «نشاط الوكيل»:** the newest 50 agent steps (time, decision, summary, tool,
  confidence) and the live-connection badge. Always rendered.
- **Robot panel «الروبوت»:** rendered only when the case has an open robot step, or at least
  one run, or the runs request failed.

`documents[]` is returned by the API but not rendered.

| State | What the user sees |
|---|---|
| Not signed in, session ended, suspended account | the app shell's sign-in screen (`components/layout/app-shell.tsx`) with the reason, not the page. A 401 renews the token silently and repeats the request once; only a second 401 ends the session |
| Loading | «جارٍ التحميل…» (the agent panel shows the same text while its steps load) |
| Empty | only after a request that succeeded with nothing (`lib/panel-state.ts`): agent panel «لا توجد قرارات للوكيل بعد.»; robot panel with an open robot step and no run «لم يُشغَّل الروبوت لهذه الحالة بعد.»; a run without steps «لا توجد خطوات بعد.» |
| Error (network / 5xx) | after 3 automatic retries (1 s, 2 s, 4 s): «تعذّر عرض هذه الصفحة», the API's message (or «تعذّر الاتصال بالخادم…» when it was not reached) and «إعادة المحاولة» |
| 403 and 404 | «تعذّر عرض هذه الصفحة» with «هذه الحالة غير موجودة.», at once and without a retry button (`isNotFoundError` in `lib/query-retry.ts`). The API's own `detail` is not shown, so a user without any role reads the same text as for a missing case |
| An id the API could never hold (`abc`, `0`, `-1`, `1.5`, `1e3`, above 32 bits; `lib/route-id.ts`) | no request is sent: the Arabic not-found page `app/cases/[id]/not-found.tsx` inside the app shell, «هذه الحالة غير موجودة.» and «العودة إلى الحالات». Any other unknown URL: `app/not-found.tsx`, «الصفحة غير موجودة» (HTTP 404) |
| 429 | repeated once after `Retry-After` when the wait is short (`lib/rate-limit.ts`); otherwise the error box with the API's message and «إعادة المحاولة» |
| A panel's request failed (`GET .../agent-steps`, `GET .../robot-runs`) | inside that panel: the API's message (or «تعذّر تحميل نشاط الوكيل.» / «تعذّر تحميل تشغيلات الروبوت.») and «إعادة المحاولة», never the panel's empty text. Agent steps that arrive on the stream are still listed under the message. The rest of the page stays |
| Stream | badge «جارٍ الاتصال…», then «مباشر»; lost: «انقطع الاتصال، جارٍ إعادة الاتصال…» (back-off up to 30 s, a 5xx included) and the page keeps the last data; refused for good (a 4xx, or a second 401 after one silent renew): no badge and the message in red in the agent panel; closed or cancelled case: no badge |

Live updates: `hooks/use-case-live.ts` opens the stream (`lib/case-stream.ts`, a fetch-based
SSE client that sends the Bearer token and `Last-Event-ID`). `agent_step` events are merged
into the agent panel by id; `task` and `case` events refetch the case; `robot_run` and
`robot_step` events refetch the runs (one refetch per 300 ms burst). No stream for a closed
or cancelled case. The robot panel also polls the runs every 5 s while one is queued, ready
or running.

**What each role sees.** Every role that can read the case sees the same header, timeline,
agent panel and robot runs (with screenshots). The browser never checks a role name: the
task panel and the robot buttons follow the task's assignee, the `permissions` of `GET /me`,
the task's `can_run_robot` and, for «إلغاء التشغيل», the run's own `can_cancel`. Permissions are read with `can()` in `lib/permissions.ts`,
the one helper of `web/`: it expands wildcards as the backend's Casbin matcher does (`*:*`,
`robots:*`, `*:read`). The API checks every action again.

| Who | Task panel | Robot buttons |
|---|---|---|
| The task's assignee (any role) | yes, for the first task of the timeline they can act on | no |
| `licensing_manager`, not the assignee | only for an `escalated` task (`tasks:complete_escalated` in `permissions`) | «إلغاء التشغيل» only, on a run whose `can_cancel` is true (`robots:cancel_any`: a queued, ready or running run) |
| `admin`, not the assignee | as the licensing manager: `*:*` grants `tasks:complete_escalated` | as the licensing manager (`*:*` grants `robots:cancel_any`) |
| The portal account's robot operator (`can_run_robot`) | no | «تشغيل الروبوت» on the open robot step (disabled while a run of the step is active); on a run of that step: «تشغيل على جهازي» when it is `ready` and this tab did not launch it; «إلغاء التشغيل» on any run whose `can_cancel` is true (queued, ready or running), behind a confirm dialog |
| `viewer`, anyone else | no | no |

The task panel's form (`components/tasks/task-action-form.tsx`, `lib/human-tasks.ts`):
- a `human` step in `assigned`, `rejected` or `escalated`: an optional note and «تم التنفيذ»;
  a returned task shows «سبب الإرجاع»;
- an `approval` step in `assigned` or `escalated`: «اعتماد» / «رفض» (the note is mandatory
  to reject);
- a task handed to a person (`check_result.handoff`, any step type) in `assigned` or
  `escalated`: the hand-off reason, a mandatory note and «تسجيل القرار وإغلاق المهمة»;
- «إرفاق الإثبات» when the step has `requires_evidence` (not on approvals) **and** the user
  holds `documents:create`: PDF, JPEG, PNG or WEBP up to 10 MB, checked in the browser and
  again by the API; the button stays disabled until a file is picked. Without
  `documents:create` there is no picker: a note says that someone with upload permission
  must attach the evidence, and the button stays disabled (§8). The same form is on «مهامي».
A failed action shows the API's message under the form; nothing is retried.

## 6. Tests that prove it

| What | Test |
|---|---|
| Shape and timeline | `tests/test_cases.py`: `test_case_detail_api_shape`, `test_case_detail_timeline_has_every_step`, `test_closed_case_has_no_current_step` |
| Every role and caller on every route | `tests/test_authz_matrix.py::test_route_x_role`; `tests/test_cases.py::test_every_role_may_read_cases`, `test_new_endpoints_need_a_token` |
| Another branch or tenant is a 404 | `tests/test_authz_scope.py`: `test_an_object_of_another_branch_is_not_found` (all four reads), `test_another_tenants_case_is_not_found`; `tests/test_agent_read_api.py::test_agent_steps_of_a_case_outside_the_scope_are_a_404` |
| Stream | `tests/test_case_stream.py`: `test_stream_follows_the_branch_scope`, `test_stream_resumes_after_last_event_id`, `test_stream_takes_the_token_from_the_header_only`, `test_stream_closes_when_the_token_expires` |
| Robot button | `tests/test_robots.py::test_case_detail_shows_the_button_to_the_account_operator_only` |
| Rate limit | `tests/test_rate_limit.py`: `test_reads_and_writes_count_separately`, `test_every_operation_documents_the_429_with_retry_after` |
| Web | `web/src/lib/`: `permissions.test.ts` (exact, resource wildcard, action wildcard, `*:*`, no match), `panel-state.test.ts` (an error is never empty), `route-id.test.ts`, `human-tasks.test.ts` (admin and escalated tasks, `evidenceMode`), `case-stream.test.ts`, `sse.test.ts`, `query-retry.test.ts`, `rate-limit.test.ts`, `evidence.test.ts`, `agent-steps.test.ts`, `robot.test.ts`, `coalesce.test.ts`; the launching tab: `robot-session*.test.ts`, `robot-js.test.ts`, `robot-process-lock.test.ts` (two tabs, one process: "refuses a second tab's start of the same process while the first tab's job runs", "frees the process once the robot took a stop, also when the job's end is never reported", "starts as before when the browser has no Web Locks"), `robot-previous-session.test.ts` ("shows the notice after a reload while the run's job had not ended, and stops nothing", "keeps no token in the browser's record", "lets two tabs write and remove their records without losing the other's", "keeps the record of a job a tab still follows, however old and however many there are", "never keeps a session from starting or ending when storage throws"), `robot-launch-hardening.test.ts` (the run button that came back: "sends nothing: no new launch block, no cancel, and the robot keeps its tokens", "sends nothing while the other tab's job for the run still runs", "holds the run's lock from before the start until the run's job ended"; bounded memory: "keeps the newest cancel marks only, and they still hold a late launch block back", "keeps the mark of a run whose launch is still on its way, however many cancels follow", "forgets a run's job as soon as it ended, without waiting for the next launch"); `components/layout/nav.test.ts` (wildcards). Library tests: no component test of the page yet |

## 7. Security notes
- **IDOR/BOLA:** the case id is a plain integer, so scope is checked on every read; out of
  scope and other tenants answer 404 with the missing-case text (tests in §6). A new read
  under `/cases/{case_id}` must go through `scoped_case()` and join the list in
  `tests/test_authz_scope.py`.
- **Rate limits** (`api/ratelimit.py`): reads `RATE_LIMIT_READ` (default 300/minute) per
  (tenant, user); the stream counts once per connection; 429 with `Retry-After`.
- **Tokens:** the stream takes the access token from the `Authorization` header only, never
  the query string; it closes when the token expires. A role revoked while a stream is open
  takes effect at the next reconnect, at most one token lifetime.
- **Presigned screenshot URLs** are short-lived and never logged.
- No user-supplied text is written by these reads; `case_id`, `limit`, `offset` and
  `Last-Event-ID` are bounded integers.

## 8. Known limits and follow-ups
- `documents[]` is not shown on the page; there is no document download endpoint yet (when
  it is added it writes `document.download`, `docs/AUDIT.md`).
- No operation cancels a case yet (the state exists only).
- The run card shows «إلغاء التشغيل» from the run's `can_cancel` alone (a queued, ready or
  running run; the account's robot operator or `robots:cancel_any`, so a licensing manager
  has it too), behind the confirm dialog. «تشغيل على جهازي» stays with the task's
  `can_run_robot` (`lib/robot-cancel.ts` `runCardActions`, `robot-cancel.test.ts`).
- Cancelling a running run and the robot: a run a robot console holds is stopped by the
  console (`docs/features/robot-console.md`, "On `stop_run`"). A run launched from a
  browser tab («تشغيل على جهازي») is stopped by that tab (`web/src/lib/robot-session.ts`):
  - **How the tab learns of the cancel.** From its own card (`cancelRunFromCard`, once the
    platform accepted the cancel), from its next heartbeat (409 `code: run_cancelled`, a
    cancel from another browser; within one heartbeat period, 15 s by default), or from the
    case page's run list (refreshed every 5 s and on stream events;
    `endSessionOfFinishedRun`). All three go through one step (`finishSession`): whoever
    comes second joins the stop already asked, so the robot is asked once.
  - **The session waits for the stop.** A cancelled run whose job still runs keeps its
    session, heartbeats included, while the tab asks Robot JS to stop the process: an
    attempt the robot refuses or does not answer in 20 s is sent again after a heartbeat
    period, three times in all. The session ends when the robot took the stop, when the job
    ended, or after the last attempt; in that last case the run's card shows
    `robot.cancelStopUnsure` (check the robot PC) until the job ends after all (`robot-js.ts`
    tells the card when it does) or the next launch from the tab. The card's own cancel does
    not wait for the robot: its button is free as soon as the platform accepted the cancel,
    and the message comes from the session.
  - **By job, never by name alone.** Every attempt is for the job the tab started for that
    run: once it has ended, another job of the same process (a later run, a run the robot
    console in the same tab took) is never asked to stop.
  - **Other endings.** `run_completed`, `run_failed`, `run_expired`, a 409 without a code
    and a 404 end the session and stop nothing: the platform decides.
  - **Cancel and launch from the same tab.** A run this tab cancelled is never started: a
    launch block that arrives after the accepted cancel (the launch request was answered
    first, its answer came later; «تشغيل الروبوت» or «تشغيل على جهازي») starts no job and no
    heartbeat, and neither does a run cancelled while the tab was asking for its Web Lock. A run cancelled while Robot JS is still starting it gets no session; the job
    that started after all is stopped the same way (attempts and message included), and the
    session of another run launched meanwhile is not touched.
    A run whose session another launch replaced (before its cancel, while the cancel was
    being sent, or right after a start that answered during the cancel) still has its own job
    stopped: the tab keeps each run's job by run id while it runs. The newer run keeps its
    session.
  - **One job of a process per tab.** Robot JS stops by process, so `robot-js.ts` accepts
    no start while a start or a stop of the process is in flight, or while its job runs and
    the robot has not taken a stop for it. «تشغيل على جهازي» then answers
    `robot.launchError.busy` and asks the platform to cancel the new run. Every launch error
    (`busy`, `missing`, `processMissing`, `failed`) says the run was cancelled and the
    account released only when that cancel was accepted; otherwise the message is
    `robot.launchErrorNotCancelled.*`. A second «تشغيل على جهازي» for a run this tab is
    already launching sends no launch request (`robot.launchError.alreadyStarting`).
  - **Missing components.** Each call waiting for Robot JS when it reports
    `missing-components` has its own entry: a check and a start that wait together are both
    answered, and the process name is not left reserved. A start reported as missing starts
    no job if Robot JS answers it later.
  - **One job of a process among the browser's tabs.** The tab that starts a process also
    holds a Web Lock named after it for as long as the job keeps the tab itself busy: until
    it ends, or the robot took a stop for it (`lib/robot-process-lock.ts`; the robot
    console's starts too). A start from another tab of the same browser meanwhile is
    `busy`, exactly as in the tab itself. The browser frees the lock when the tab closes or
    reloads. Without Web Locks (an insecure context, an old browser, a refusal) nothing is
    locked and the per-tab rule alone applies. Another browser or another PC is not covered:
    that is the platform's to refuse ("The platform decides" below).
  - **The run button that comes back.** The platform keeps a run `ready` until its robot's
    first callback, so once another run has taken the tab's session, the card of a run
    whose job this tab started offers «تشغيل على جهازي» again. Pressing it sends nothing
    while that job runs (`robot.launchError.alreadyRunning`, `followsJobOf`), and nothing from
    the same card in another tab of the browser while the tab that started the job still
    follows it (`robot.launchError.alreadyRunningElsewhere`): that tab holds a second Web
    Lock named after the run, from before the start until the job ended, so the answer is
    about this run and not about some job of the same process. A tab that finds the lock
    taken only after its launch request (another tab was faster) starts nothing and cancels
    nothing, with the same message. And whenever a failed launch ends in a
    cancel the platform accepted, the tab treats it as its own cancel: the run is marked and
    what the tab holds for it (a session, a job) is ended or stopped.
  - **After a closed or reloaded tab.** The browser keeps, in localStorage, one entry per
    run (named after the run id) with the process name and the time of each job a tab
    started from a card and that has not ended (`lib/robot-previous-session.ts`; never a
    token). An entry is written and removed whole, so two tabs never overwrite each other's
    record, and it stays for as long as a tab follows its job: there is no cap on their
    number or age while the run's lock is held. A page that loads and finds a record whose
    job no tab follows (not this page, and no tab holds the run's Web Lock) shows
    `robot.previousSession.notice` above every page: the robot may still be working, check
    it in UiPath Assistant on the robot PC and stop it there; the text says that cancelling
    the run on the platform does not stop that robot. «تم التحقق» removes the notice and
    its records; a record nobody follows or dismisses goes after 24 hours.
    **Nothing is stopped automatically**: the page has no handle of that job,
    and a stop by process name could reach another run's job (owner decision 2026-12-30).
    The notice does not ask the platform: a tab that goes away fails its run within a minute
    (`TAB_CLOSED`) while the robot may go on, so the run's status says nothing about the
    robot. A job that ended while no page was open still shows the notice once. Where Web
    Locks is missing, a second tab shows it while the first still follows the job.
  - **What the tab remembers is bounded.** The cancel marks keep the newest 100 runs (a
    launch block can be seconds late, not hundreds of cancels late; the mark of a run whose
    launch is still on its way here is never dropped), and a run's job is
    forgotten as soon as it ended, not at the next launch. A stop already being asked holds
    its own session, so pruning never drops it; a cancel after another launch replaced the
    session still finds the run's job while it runs.
  - **Not handled yet.** A run cancelled after its tab was closed or reloaded is stopped by
    nobody (the notice asks the operator to look), and the confirm dialog still promises no
    stop. A job started for a run that was cancelled while starting has no record for the
    next page. A start or a stop Robot JS never answers keeps the process busy, now for
    every tab, until the page that asked is reloaded; while a cancelled run's stop is still
    being asked, its card keeps the «launched here» note and shows no "stopping" state.
    A cancel of a run whose session another launch replaced may be asked twice in a rare
    order (the robot still gets one stop request at a time).
  - **The platform decides.** `POST /robot-runs/{id}/launch` gives the launch block of a
    `ready` run once: a second launch, or one whose process is already live on the portal
    account, is refused with 409 `code: run_already_live` and the running job keeps its
    tokens (PR #176, `tests/test_robot_duplicate_launch.py`). The web shows the 409's Arabic
    `detail` and cancels nothing. That also covers what the web cannot: two tabs that press
    the same card's run button at the same moment, another browser, another PC. The locks
    above spare the request and answer sooner.
- **Evidence without upload permission (open, a backend/permissions decision):** a step with
  `requires_evidence` can be assigned to a role without `documents:create` (`procurement`,
  `regional_manager`, `finance_approver`). The page now says so instead of offering a picker
  that ends in a 403, but that user still cannot complete the task: nobody else has a
  screen to attach evidence to someone's task. Either the role gets `documents:create`, or
  such steps are never assigned to it, or the page lets the assignee choose a document the
  case already has (`check_evidence` accepts any document of the same case).
- `/cases/abc` renders the Arabic not-found page with HTTP 200, not 404: the route is
  partially prerendered and Next keeps the status once streaming has started. An unknown URL
  outside a dynamic route answers 404.
- Stream events may arrive twice or out of id order: the client applies them as upserts.
- No component or end-to-end test of the page in `web/`.
- Rate limits are counted per API process (a shared store is a production decision,
  `docs/DECISIONS.md` 2026-12-11).

## 9. Screenshots
Local demo data (`python cli.py demo-seed`, invented `@deraah.test` users), taken with the
Playwright MCP server on 2026-12-13.

| File (`docs/features/case-detail/`) | Shows |
|---|---|
| `01-admin-escalated-task-panel.png` | `admin`, not the assignee, on an escalated task: the task panel with the evidence picker |
| `02-agent-steps-and-robot-runs-error.png` | both panel requests failing (injected 500): message and «إعادة المحاولة», no empty text |
| `03-case-id-not-a-number.png` | `/cases/abc`: the Arabic not-found page in the app shell |
| `04-unknown-url.png` | an unknown URL: «الصفحة غير موجودة» |
| `05-procurement-evidence-note.png` | `procurement` on a step that needs evidence: the note instead of the picker |
| `06-procurement-my-tasks.png` | the same form on «مهامي» |
