# Case detail

| | |
|---|---|
| Status | built (backend and web) |
| Last updated | 2026-12-13, backfilled from the code on `main` as the example for this folder |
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
Route `/cases/[id]`: `web/src/app/cases/[id]/page.tsx` (a non-integer id is `notFound()`),
`case-detail-client.tsx` (loading and errors), `case-detail.tsx` (the view).

Sections: header (asset kind, state, reference, branch, days-left badge); timeline «مسار
الخطوات»; task panel; agent panel «نشاط الوكيل» with a live-connection badge; robot panel
«الروبوت». `documents[]` is returned by the API but not rendered yet.

| State | What the user sees |
|---|---|
| Loading | «جارٍ التحميل…» |
| Empty | agent panel: «لا توجد قرارات للوكيل بعد.»; robot panel: «لم يُشغَّل الروبوت لهذه الحالة بعد.» |
| Error (network / 5xx) | «تعذّر عرض هذه الصفحة», the API's message and «إعادة المحاولة» |
| 403 and 404 | «هذه الحالة غير موجودة.», no retry (4xx is never retried); link «العودة إلى الحالات» |
| Stream lost | badge «انقطع الاتصال، جارٍ إعادة الاتصال…»; the page keeps the last data |

Live updates: `hooks/use-case-live.ts` opens the stream (`lib/case-stream.ts`, a fetch-based
SSE client that sends the Bearer token and `Last-Event-ID`); `task` and `case` events refetch
the case, robot events refetch the runs. No stream for a closed or cancelled case. The robot
panel also polls the runs every 5 s while one is active.

Actions follow what the API returns, never a role check in the browser:
- task panel only for the task's assignee, or for an escalated task when the user holds
  `tasks:complete_escalated` (`lib/human-tasks.ts`); a `human` step shows «تم التنفيذ», an
  `approval` step «اعتماد» / «رفض»; evidence upload when the step has `requires_evidence`;
- «تشغيل الروبوت» only when the open task has `can_run_robot`.

## 6. Tests that prove it

| What | Test |
|---|---|
| Shape and timeline | `tests/test_cases.py`: `test_case_detail_api_shape`, `test_case_detail_timeline_has_every_step`, `test_closed_case_has_no_current_step` |
| Every role and caller on every route | `tests/test_authz_matrix.py::test_route_x_role`; `tests/test_cases.py::test_every_role_may_read_cases`, `test_new_endpoints_need_a_token` |
| Another branch or tenant is a 404 | `tests/test_authz_scope.py`: `test_an_object_of_another_branch_is_not_found` (all four reads), `test_another_tenants_case_is_not_found`; `tests/test_agent_read_api.py::test_agent_steps_of_a_case_outside_the_scope_are_a_404` |
| Stream | `tests/test_case_stream.py`: `test_stream_follows_the_branch_scope`, `test_stream_resumes_after_last_event_id`, `test_stream_takes_the_token_from_the_header_only`, `test_stream_closes_when_the_token_expires` |
| Robot button | `tests/test_robots.py::test_case_detail_shows_the_button_to_the_account_operator_only` |
| Rate limit | `tests/test_rate_limit.py`: `test_reads_and_writes_count_separately`, `test_every_operation_documents_the_429_with_retry_after` |
| Web | `web/src/lib/case-stream.test.ts`, `query-retry.test.ts`, `human-tasks.test.ts` (library tests; no component test of the page yet) |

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
- The run card shows its cancel button from `can_run_robot`, not from the run's
  `can_cancel` flag the contract describes, so a licensing manager (`robots:cancel_any`) has
  no cancel button on this page. Frontend follow-up.
- Stream events may arrive twice or out of id order: the client applies them as upserts.
- No component or end-to-end test of the page in `web/`.
- Rate limits are counted per API process (a shared store is a production decision,
  `docs/DECISIONS.md` 2026-12-11).
