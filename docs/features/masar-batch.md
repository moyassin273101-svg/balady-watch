# Masar batch robots (work claims and per-item results)

| | |
|---|---|
| Status | backend, and web: the robot form's portal account select and the confirm-branch action (`feat/web-masar-setup`); no registered template uses the Masar steps until PR 4 (renewal v4) |
| Last updated | 2026-12-21, `feat/web-masar-setup` (web: portal account select, confirm-branch dialog); backend: `feat/backend-masar-setup` (PR 3c) |
| Owners | backend: Claude Code backend session · web: Claude Code frontend session |
| Design | `docs/features/renewal-v4-design.md` §c, §d, §j.1–4; contract `docs/rpa/MASAR_ROBOT_CONTRACT.md` v1 |

## 1. Purpose and user story
The two daily Masar robots run once a day over many licenses: they **pull** their work
(a lease on the waiting tasks) and **report per item**. The first opens a Masar request per
license and returns its number; the second reads the evictions officer's answer. Every item
gets its own verdict, so one bad item never spoils the batch.

## 2. Roles
| Role | Permissions used | Sees | May do |
|---|---|---|---|
| robot client (token, `robot-clients.md`) | its `actions` | the items of its tenant and action | claim, report |
| licensing manager | `tasks:complete` (+ `complete_escalated`), branch scope | timeline, alerts | confirms the branch name in Masar after BRANCH_MATCH_UNCERTAIN; handles 3 failures, conflicts |
| admin | `robots:manage` | portal accounts (key, portal, name) | picks the account of a robot from a list |
| users | — | — | 401 on the batch routes; the robot button refuses batch steps (409) |

## 3. API endpoints
| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `POST /api/v1/rpa/batch/{action}/work` | robot client token | `BatchWorkIn` (limit 1–200, request_key ≤ 64) | `BatchWorkOut` | lease; same key = same claim |
| `POST /api/v1/rpa/batch/{action}/results` | robot client token | `BatchResultsIn` (claim_id, contract_version, ≤ 100 items) | `BatchResultsOut` (one verdict per item) | 409 on a contract mismatch |
| `POST /api/v1/tasks/{task_id}/masar-branch` | `tasks:complete`, branch scope, own or escalated task | `MasarBranchConfirm` (name ≤ 200 after trimming) | `TaskOut` | 404 out of scope / other tenant, 403 not the caller's, 409 not an escalated Masar open task whose last escalation was `BRANCH_MATCH_UNCERTAIN` (or a request already opened), 422 bad name; the task returns to the robot (`pending`, attempts reset) |
| `GET /api/v1/admin/portal-accounts` | `robots:manage` (tenant-wide) | — | `PortalAccountItem[]` (key, portal, display_name_ar) | never the credential asset or the people |

| Status | When | `detail` |
|---|---|---|
| 401 | no, unknown, revoked or expired robot token; a user session | `رمز الروبوت غير صالح أو منتهٍ أو ملغى` |
| 403 | the token lacks the action | `هذا الروبوت غير مسموح له بهذا الإجراء` |
| 404 | unknown action | |
| 409 | `contract_version` ≠ 1 | Arabic mismatch message; nothing stored |
| 422 | limit > 200, > 100 items, malformed body | |
| 429 | rate limit | |

## 4. Data touched
| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `masar_requests` (0025) | write | `tenant_id` of the robot client | `masar.request_opened`, `masar.reply`, `masar.reply_late`, conflicts |
| `tasks` (`batch_claim_*`, `batch_client_id` (0026), `batch_attempts`, state, outcome) | write | same | in the above |
| `robot_runs` (`mode = batch`, finished rows) | write | same | in the above |
| `branches.masar_branch_name` | write | same; the confirm action: the user's branch scope | `branch.masar_name` (robot client or the confirming user) |
| `alerts`, `agent_steps` (timeline), `case_events` | write | same | — |

## 5. UI states
The robot button still answers 409 «ينفذ هذه الخطوة روبوت الدفعة اليومية» on a batch step.
Screenshots in `masar-setup/` use demo data only (`DEMO-MSR-001`, «فرع تجريبي»);
the escalated task, the empty and failed account lists and the API refusals were staged in the
browser (Playwright `page.route`), since no template opens Masar tasks before PR 4.

**Robot form (`/admin/robots`, add and edit).** «حساب البوابة» is a select filled from
`GET /admin/portal-accounts`: the account's Arabic name and its portal, the key as the value.
It is read-only on edit (the API does not change a robot's account).

| State | What the user sees |
|---|---|
| before | a free-text «مفتاح الحساب» ![The robot form before: the account key typed by hand](masar-setup/01-robot-account-before.png) |
| loading | the select is disabled and says «جارٍ تحميل حسابات البوابات…»; Save is disabled for a new robot |
| ready | the accounts by name and portal ![The account select with «حساب بلدي الرئيسي (بلدي)» chosen](masar-setup/03-robot-account-select.png) |
| empty | «لا يوجد حساب بوابة مسجّل بعد. سجّل حساب البوابة أولًا، ثم أضف الروبوت.»; Save disabled for a new robot (on edit the account is read-only: no note, Save stays enabled) ![No portal account yet: the note and a disabled Save](masar-setup/05-robot-accounts-empty.png) |
| failed | «تعذّر تحميل حسابات البوابات.» with «إعادة المحاولة»; Save disabled for a new robot (on edit: no note, Save stays enabled) ![The account list failed to load, with a retry link](masar-setup/06-robot-accounts-failed.png) |
| another portal | the #129 warning, now by the chosen account's portal, naming the step's account ![A Masar account on a Balady step: the warning](masar-setup/07-robot-portal-warning.png) |
| API 422 | on create, the API's Arabic detail next to a field only when the form can see the cause, checked in the API's order: the account when it is not in the list or the step belongs to another portal; else the action when the step has no default action on the chosen account's portal and none is chosen; anything else at the form's foot. On edit (activating a robot on another portal's step) always at the form's foot, since the account and step are read-only. Changing the step, account or action clears those server messages ![The API's 422 detail under the account field](masar-setup/04-robot-account-422.png) |

**Confirm the Masar branch (`/tasks` card and the case page's task panel).** Shown only when
the API marks the task as waiting for it: `state = escalated` and `check_result.code =
BRANCH_MATCH_UNCERTAIN` (the reason text, which also names the robot's candidates, is never
parsed). The existing hand-off form stays beside it.

| State | What the user sees |
|---|---|
| before | the hand-off form only ![The escalated Masar task before: no confirm action](masar-setup/02-task-card-before.png) |
| waiting | a note and «تأكيد اسم الفرع في مسار» ![The task card with the confirm action](masar-setup/08-task-card-action.png) ![The same action in the case page's task panel](masar-setup/12-case-panel-action.png) |
| dialog | one text field, 1–200 characters after trimming (inner spaces collapsed, as the API stores it) ![The dialog with a branch name typed](masar-setup/11-dialog-filled.png) |
| invalid | empty: «اكتب اسم الفرع كما يظهر في مسار.»; over 200: «اسم الفرع أطول من 200 حرف.»; the confirm button disabled ![The dialog's empty-name error](masar-setup/09-dialog-empty.png) |
| refused | 404 / 403 / 409 / 422: the API's Arabic detail in the dialog; anything else: «تعذّر تأكيد اسم الفرع. حاول مرة أخرى.» ![A 409: the task is no longer waiting for a name](masar-setup/10-dialog-409.png) |
| done | the dialog closes and the list or the case reloads; the task is back with the Masar robot (`pending`) |

Web needs from the backend (not worked around):
- **Candidates:** `TaskOut` / `MyTaskOut` carry no candidates (they are in the robot run and
  in `check_result.reason` as text only), so the dialog has no radio options. Wanted: e.g.
  `check_result.candidates: [{name, score}]` declared in the contract.
- **A declared waiting field:** `check_result` is an open object in `openapi.json`; the web
  reads its `code` key as the backend sets it. Wanted: that key (or a typed field such as
  `waiting_for: "masar_branch"`) declared in the schema, so a rename breaks the contract check.
- A request already opened for the case is not visible on the task; the API answers 409 then.

## 6. Tests
`tests/test_masar_setup.py` (PR 3c): the manager confirms the name → branch name stored and
audited, task back to the robot, next work item carries it; empty / long name 422; not
waiting (pending, or request opened) 409; someone else 403; another tenant 404; portal
accounts list without credentials, this tenant only, 403 for a non-admin; a robot on a step
of another portal 422 on create and on activation (the right portal: 201 / 200); batch
robots and failed batch runs in the robot list and diagnostics (were a 500); both
`ROBOT_ACTIONS` lists match.
`tests/test_masar_batch.py`: agreed item fields only; same request_key → same claim; limit
422; action not held → 403 (work and results); lapsed leases → attempt, 3 → licensing
manager; done → request + task done + run + branch name; repeat → already_recorded; other
number → conflict + alert; expired claim → invalid; one bad item among good ones;
BRANCH_MATCH_UNCERTAIN → escalated with candidates; contract mismatch 409; another tenant's
work id → unknown, the same answer as a missing one, nothing touched; a request_key reused
by another client or action returns nothing of theirs; `done` with no saved branch name and
a missing or < 0.9 score → invalid; the robot button's 409; user session 401.
`tests/test_masar_replies.py`: recorded (closure yes / no, reply on the request, naive UTC);
no_reply → acknowledged, lease released, no attempt; already_recorded and conflict (first
stays, alert, audit denied); late reply on a closed case → stored, case_closed, nothing
reopened; unknown for another tenant's work id, another case's number or a missing work id
(audited denied, no detail); invalid for a Hijri, offset-less or date-only `replied_at`,
reply_text > 2000, bad closure, no work_id, expired lease; the engine branches on
`closure` / `no_closure`. `tests/test_masar_mock.py`: the mock robot end to end (ok,
uncertain, no_reply, closure). `tests/test_masar_claim_pg.py` (integration): two claims at
the same moment never share a work_id.

Web (`feat/web-masar-setup`): `web/src/lib/masar-branch.test.ts` (waiting only on
escalated + the code, never from the reason text; name empty, > 200, trimmed, exactly 200;
the route and body; each of 404/403/409/422 shows the API's detail, 500 and a network
failure the generic message; every Arabic key present), `web/src/lib/portal-accounts.test.ts`
(loading, failed, empty, ready; Save blocked for a new robot until an account can be chosen;
an edited robot's missing account kept; portal labels), `web/src/lib/robot-form.test.ts`
(the portal-based warning; which field a create 422 goes under, form-level when unknown; the action check per portal; server messages cleared when the step changes). Browser check (Playwright, local
stack as admin): every state in §5, the trimmed body sent, the list reloads after a confirm.

## 7. Security notes
- The tenant is always the robot client's; every lookup filters by it. An unknown work id or
  request number gets `unknown` with the same answer whether or not another tenant has it.
- Item fields are the agreed ones only (data minimisation); request numbers are validated.
- Each item is its own transaction; an unexpected error is logged with its trace and the item
  answers `invalid` with a generic Arabic detail.
- Work calls lock their candidate rows on Postgres (`FOR UPDATE SKIP LOCKED`); a held claim
  is returned only to the client and action that made it (`tasks.batch_client_id`).
- A reply names its work_id and that task's request number; any other pair is `unknown`.
- Codex round owed after 2026-12-22 (`docs/REVIEW_GATE.md`).

## 8. Limits
- Split (over 400 lines): PR 3a opening, PR 3b replies and the mock robot, PR 3c the
  confirm-branch action, the portal accounts list and the robot/portal check (done).
  **PR 3d** (`feat/backend-masar-adapter`, done): the adapter and registry shape of §a
  (`template_versions`, `extra_accounts`, `RobotSpec.account_key` and `mode`, registry by
  (kind, version)) and `ensure_robot_setup` for robots on an extra account (seeded only once
  the tenant has it); tests `tests/test_portal_versions.py`. The Balady adapter declares no
  Masar account or robot until template v4 (PR 4), so batch robots are still added by hand.
  Also in 3d: confirm-branch answers 409 unless the task's last escalation was
  `BRANCH_MATCH_UNCERTAIN` (not three failures such as `REQUEST_NO_NOT_READ`,
  `RETRY_NEEDS_CHECK` or lapsed leases): the code is kept in the task's `check_result`.
- One Masar request per case; a duplicate in Masar after a lost report is handled by hand
  (design "Known limits").
