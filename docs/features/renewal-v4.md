# Balady renewal v4 (Masar clearance before the submission)

| | |
|---|---|
| Status | backend built: PR 4a (template, per-tenant switch, waiting stages), PR 4b (manual Masar reply, closure decision, Masar task fields of #136); web: PR (a) `feat/web-renewal-v4` (switch, waiting text, manual reply), PR (b) `feat/web-renewal-v4-closure` (closure decision, branch confirm, outcomes) |
| Last updated | 2026-12-22, PR 4b (`feat/backend-masar-closure`) |
| Owners | backend: Claude Code backend session · web: frontend session |
| Design | [`renewal-v4-design.md`](renewal-v4-design.md) §a, §b, §e; robots: [`masar-batch.md`](masar-batch.md), `docs/rpa/MASAR_ROBOT_CONTRACT.md` |

## 1. Purpose and user story
As an admin, I switch a tenant's Balady renewal to v4, so that every new renewal case first
asks Masar for an eviction clearance: no closure → v3's steps unchanged; closure → the
licensing manager decides to transfer or cancel the license. As a licensing manager, I see
how long a case has been waiting for Masar's reply, and I am alerted after 3 days and the
case is escalated after 7.

The licensing manager can also enter Masar's reply by hand, and takes the closure decision:
transfer the license to another branch, or cancel it. Out of scope: web screens (frontend
session).

## 2. Roles

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| admin | `case_settings:manage` (`app/authz.py`) | the renewal version of each kind | switch v3 ↔ v4 |
| licensing_manager | `cases:read`, `tasks:*` (existing); `masar_replies:record`, `closure_decisions:decide` (new) | the waiting text, the Masar fields; alerts | enter the reply; take the closure decision (assigned to them, or escalated) |
| other roles | none new | | 403 on the switch |

## 3. API endpoints

| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/renewal-versions` | `require_global("case_settings","manage")` | none | `list[RenewalVersionOut]` | kinds with more than one version |
| `PUT /api/v1/admin/renewal-versions/{template_kind}` | same | `RenewalVersionSet` (`version`, `extra="forbid"`) | `RenewalVersionOut` | audited; only cases opened afterwards |
| `GET /api/v1/cases/{case_id}`, `GET /api/v1/me/tasks` | existing | | `TaskOut.waiting_ar` (new, nullable) | «في انتظار إفادة مسار منذ N أيام» while the reply step waits |
| `POST /api/v1/tasks/{task_id}/complete` | existing | | | 409 on `masar_clearance_reply` and `closure_decision` (their own actions) |
| `POST /api/v1/tasks/{task_id}/masar-reply` | `require("masar_replies","record")` + task scope | `MasarReplyIn` (`closure`, `reply_text` ≤ 2000, `replied_at` with offset; `extra="forbid"`) | `MasarReplyOut` (`verdict`: `recorded` / `already_recorded`, `task`) | reply step `pending` or `escalated`; audited `masar.reply` (`manual: true`) |
| `POST /api/v1/tasks/{task_id}/closure-decision` | `require("closure_decisions","decide")` + task scope | `ClosureDecisionIn` (`decision` transfer / cancel, `target_branch_id`, `reason`; `extra="forbid"`) | `TaskOut` | one transaction: license, task, case closed with the outcome |
| task view (`TaskOut`, `MyTaskOut`) | existing | | `waiting_for` (`masar_branch` / null), `masar_branch_candidates` (`[{name, score}]` / null), `masar_request_open` (bool on a Masar step / null) | the web's requests from #136 |

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | |
| 403 | not an admin | |
| 404 | unknown kind, or a kind with one version; a task or target branch out of scope or another tenant's | Arabic |
| 409 | v4 without the `masar_main` account or an active batch robot on each Masar step | Arabic, lists what is missing |
| 409 | reply: not a waiting reply step, no Masar request, another answer recorded, case closed; decision: not waiting, target has a current license of the same kind (a cancelled one does not count), target inactive | Arabic |
| 403 | reply / decision: the role lacks the action on the branch; a decision task neither the caller's nor escalated | Arabic |
| 422 | unknown version, extra field; `replied_at` without offset, in the future or before the request; text > 2000; transfer without target or to the same branch; cancel without reason | |

## 4. Data touched

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `case_settings` (migration `0027`) | write | `tenant_id` from the principal / CLI | `case_settings.renewal_version` (409 refusals: outcome `failed`) |
| `workflow_templates` | write (v4 created / reactivated) | tenant | |
| `tasks.sla_stage`, `alerts`, `notifications`, `agent_steps`, `cases.state` | write (waiting stages) | tenant of the case | none (alerts) |
| `masar_requests`, `tasks` | write (manual reply) | tenant + task's branch scope | `masar.reply`, `masar.reply_conflict` (denied) |
| `assets` (`branch_id` / `status`), `tasks`, `cases` | write (closure decision) | tenant; both branches in scope | `asset.transfer` (before/after branch), `asset.status`, `case.closure_decision`, `case.close` |

## 5. UI screens and states (web)
Screenshots: [`renewal-v4/`](renewal-v4/). The v4 task states are **staged**: the demo seed
has no v4 case, so the shots from 05 on rewrite `GET /cases/4` and `GET /me/tasks` in the browser
with invented demo data (case BW-CASE-000004, branch TBK-001, ids 9001 to 9003). The
version switch (02 to 04) and the refusals marked "real" are the local API's own answers.

**Renewal version (admin), PR (a).** `/admin/renewal-versions`, «إصدار مسار التجديد» in the
«المزيد» menu, guarded by `case_settings:manage` (only the admin; the API refuses others with
403). One card per kind (`GET /admin/renewal-versions`): the versions as radio options, the
current and the default marked in words. «حفظ» opens a confirmation: «الحالات المفتوحة تبقى
على إصدارها؛ الإصدار الجديد للحالات الجديدة فقط». `PUT /admin/renewal-versions/{kind}`.

| State | What the user sees |
|---|---|
| before | no such page ![The «المزيد» menu before](renewal-v4/01-more-menu-before.png) |
| menu | the new item ![The «المزيد» menu with «إصدار مسار التجديد»](renewal-v4/01-more-menu-after.png) |
| ready | ![Balady renewal: version 3 current and default, version 4 offered](renewal-v4/02-versions-after.png) |
| confirm | ![The confirmation: from version 3 to 4, open cases keep theirs](renewal-v4/03-versions-confirm.png) |
| 409 (real) | the API's Arabic detail as sent (it names the missing account and robots) and a link to «إدارة الروبوتات» (`/admin/robots`) ![The 409: the Masar account and two batch robots are missing](renewal-v4/04-versions-409.png) |
| 403 / 404 / 422 | the API's detail in the dialog; other failures: a generic Arabic message |

**Waiting text, PR (a).** `TaskOut.waiting_ar` is shown as sent, with its status in words:
under the reply step in the timeline, in a «إفادة الإخلاء من مسار» panel on the case page,
and on a task card when `/me/tasks` lists such a task. Tone: «مصعّدة» (red) when the case is
`escalated`, else «بانتظار الإفادة» (neutral); see "needs backend" for the alert stage.

| State | What the user sees |
|---|---|
| before | the reply step with no waiting text and no action ![Case page on main](renewal-v4/05-case-waiting-before.png) |
| waiting | ![The waiting panel and the timeline text, 4 days](renewal-v4/05-case-waiting.png) |
| escalated | ![«مصعّدة: في انتظار إفادة مسار منذ 8 أيام»](renewal-v4/09-waiting-escalated.png) |

**Manual Masar reply, PR (a).** «تسجيل الإفادة يدويًا» in that panel, on the reply step (the robot
step whose outcomes are `closure` / `no_closure`) while it is pending with `waiting_ar` (a
request is open) or escalated (from PR (b); the panel then says no reply is recorded yet),
and only with `masar_replies:record`. The form: closure yes / no (radio, required), the text (optional, up
to 2000 characters), the date and the time on a Riyadh clock (default: now), sent as
`2026-12-22T09:30:00+03:00`; a time in the future is refused before sending.
`POST /tasks/{task_id}/masar-reply`; `recorded` refreshes the case.

| State | What the user sees |
|---|---|
| future time | «لا يمكن أن يكون وقت الإفادة في المستقبل.» ![The form with a future time](renewal-v4/06-reply-future.png) |
| refused (real 404) | the API's detail in the dialog ![«هذه المهمة غير موجودة»](renewal-v4/07-reply-refused.png) |
| already recorded | «سُجّلت هذه الإفادة من قبل، ولم يتغير شيء.» and «إغلاق» ![already_recorded](renewal-v4/08-reply-already.png) |
| 403 / 409 / 422 | the API's Arabic detail in the dialog |

**Closure decision, PR (b).** On the `closure_decision` task (a person's step whose
outcomes are `transfer` and `cancel`, while `assigned` or `escalated`), in «مهمتك» on the case
page and on its «مهامي» card. «تم التنفيذ» is not offered there (the API answers 409).
`POST /tasks/{task_id}/closure-decision`; the case closes on success.
- «نقل الترخيص»: a branch picker of the user's branches from `GET /branches` (the API lists only
  active ones in scope) without the license's current branch, then «متابعة» shows what will
  happen and «تأكيد النقل» sends `{decision: "transfer", target_branch_id}`.
- «إلغاء الترخيص»: a red dialog («لا يمكن التراجع عن إلغاء الترخيص…»), the reason required (up
  to 2000 characters, `ClosureDecisionIn.reason`), «تأكيد الإلغاء» sends `{decision: "cancel", reason}`.

| State | What the user sees |
|---|---|
| before | «تم التنفيذ» with a note, which the API refuses ![The decision task on main](renewal-v4/10-decision-task-before.png) |
| waiting | the two actions, and the reply's outcome in the timeline ![«نقل الترخيص» and «إلغاء الترخيص»](renewal-v4/10-decision-task.png) |
| transfer confirm | ![The chosen branch and what will happen](renewal-v4/12-transfer-confirm.png) |
| 409 (staged) | the API's detail as sent ![«للفرع المنقول إليه ترخيص حالي من النوع نفسه»](renewal-v4/14-transfer-409.png) |
| cancel | the warning, the required reason ![«اكتب سبب الإلغاء.»](renewal-v4/13-cancel-reason.png) |
| 403 / 404 / 422 | the API's Arabic detail in the dialog (404: branch out of scope) |
| no branch | «لا يوجد فرع نشط آخر ضمن صلاحيتك.»; the branches failed to load: a note |
| «مهامي» | ![The decision task's card on /tasks](renewal-v4/18-tasks-cards.png) |
| done | the case closed with its outcome; each step's outcome in the timeline ![Closed with «نقل الترخيص»](renewal-v4/17-case-closed-transfer.png) |

**Confirm the Masar branch, PR (b).** Shown when `waiting_for == "masar_branch"` and
`masar_request_open` is not true (no longer `check_result.code`). The robot's
`masar_branch_candidates` are radio options, best score first, with the score in percent;
«اسم آخر» opens the free-text field (the only field when there is no candidate).

| State | What the user sees |
|---|---|
| before | the free-text field only ![The dialog on main](renewal-v4/15-branch-before.png) |
| candidates | ![Two candidates with 82% and 64%, and «اسم آخر»](renewal-v4/15-branch-candidates.png) |
| other name | ![«اسم آخر» with the text field](renewal-v4/16-branch-other.png) |

**Outcomes, PR (b).** A finished step's `outcome` and the case's `outcome` in Arabic:
closure «إغلاق الفرع», no_closure «لا إغلاق», transfer «نقل الترخيص», cancel «إلغاء الترخيص»;
an unknown value is shown as the API sent it.

### Needs backend (web)
1. **The waiting stage on the task.** The 3-day alert is not visible: `TaskOut` / `MyTaskOut`
   carry no stage for the reply step (`MyTaskOut.sla_stage` is the SLA's, null there). The
   web shows «مصعّدة» only from the case's `escalated`. Ask: a `waiting_stage` (0 / 1 / 2).
2. **The reply step in «مهامي».** `/me/tasks` lists tasks assigned to the user; the reply step
   is a robot's, so the licensing manager reaches the manual reply from the case page only.
3. **A structured 409 on the switch.** The missing account and robots come inside the text
   only, so the web shows the detail as sent rather than a list. Ask: `missing: [...]`.
4. **A step key or `waiting_for: "masar_reply"`.** PR (b) offers the manual reply on an
   escalated reply step too (the API takes it while `pending` or `escalated`, and `waiting_ar`
   is null once escalated), finding the step by its outcomes `closure` / `no_closure`. An
   explicit field would replace that inference.
5. **The decision's target branches.** `GET /branches` is scoped by `branches:read`, the
   decision by `closure_decisions:decide`; where the two differ the picker can offer a branch
   the API refuses (404, shown as sent). A list of allowed targets would close the gap.

Seen while testing, not changed here: the confirm-branch task also shows the #136 hand-off
form («تسجيل القرار وإغلاق المهمة») under the new action.

## 6. Tests that prove it

| What | Test |
|---|---|
| template v4, approval-skip rule | `tests/test_renewal_v4_template.py` |
| switch: refusal 409 + audit, 403/404/422, new cases only, back to v3, other tenant, CLI | `tests/test_renewal_switch.py` |
| mock robot end to end: no closure → v3, closure → decision, wait 3/7 days, env bounds, confirm_branch under v4, «تم» refused | `tests/test_renewal_v4_flow.py` |
| Postgres (integration) | `tests/test_renewal_v4_pg.py` |
| manual reply and closure decision: every 401/403/404/409/422, conflict, one transaction, robot's closure → transfer / cancel, task view fields | `tests/test_masar_closure.py` |
| web: the switch (versions, PUT body, 409 with the robots link, 403/404/422, admin only) | `web/src/lib/renewal-versions.test.ts` |
| web: the manual reply (when offered, closure required, text ≤ 2000, Riyadh time with +03:00, not in the future, every refusal, `already_recorded`), the waiting tone and text | `web/src/lib/masar-reply.test.ts` |
| web: the closure decision (which task, the states, branch targets, reason ≤ 2000, every refusal, «تم» hidden), the branch confirm (`waiting_for`, `masar_request_open`, candidates), the outcomes | `web/src/lib/closure-decision.test.ts`, `web/src/lib/masar-branch.test.ts`, `web/src/lib/masar-reply.test.ts` |
| web: a task's dialog never shows, sends or closes for another task after a refresh, and is dropped when the task changes (A → B → A does not reopen it) | `web/src/lib/task-dialog.test.ts` |
| web: a transfer sends only a branch the refreshed list still offers; a dropped one asks for a branch again | `web/src/lib/closure-decision.test.ts` "chosenTarget" |

## 7. Security notes
The tenant comes from the principal (route) or the CLI, never the body; the body forbids
extra fields. Admin only (Casbin). The switch is audited, refused attempts too. No new
public route; the waiting stages run inside the step engine.

## 8. Known limits and follow-ups
- Waiting thresholds are calendar days from env (`MASAR_REPLY_ALERT_DAYS`=3,
  `MASAR_REPLY_ESCALATE_DAYS`=7), per the owner's PR 4 brief; the design's per-tenant
  business days are a follow-up.
- A transfer keeps the license's open alerts and history on the license; the old branch is
  not deactivated (owner's brief).
