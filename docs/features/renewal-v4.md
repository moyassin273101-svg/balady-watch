# Balady renewal v4 (Masar clearance before the submission)

| | |
|---|---|
| Status | backend built: PR 4a (template, per-tenant switch, waiting stages), PR 4b (manual Masar reply, closure decision, Masar task fields of #136); web: not built |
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

## 5. UI screens and states (for the web PR)
web: to be filled by the frontend session. Needed:
- **Admin → settings**: renewal version per kind (`GET`/`PUT /admin/renewal-versions`):
  radio 3 / 4, the 409 detail shown as is (it lists the missing account / robots).
- **Case timeline and my tasks**: show `waiting_ar` under the reply step when not null.
- **Closure decision task** (`closure_decision`, outcomes `transfer` / `cancel`): hide «تم»;
  a form: transfer (branch picker, the 409 «للفرع المنقول إليه ترخيص حالي من النوع نفسه»
  shown as is) or cancel (reason, required). `POST /tasks/{task_id}/closure-decision`.
- **Masar reply step** (pending or escalated): «تسجيل إفادة مسار» form: closure yes / no,
  text, date and time of the reply. `POST /tasks/{task_id}/masar-reply`; `already_recorded`
  is shown as «سُجّلت هذه الإفادة من قبل».
- **Confirm-branch dialog** (#136): when `waiting_for == "masar_branch"`, radio options from
  `masar_branch_candidates` plus the free-text field; `masar_request_open` replaces reading
  the 409.

## 6. Tests that prove it

| What | Test |
|---|---|
| template v4, approval-skip rule | `tests/test_renewal_v4_template.py` |
| switch: refusal 409 + audit, 403/404/422, new cases only, back to v3, other tenant, CLI | `tests/test_renewal_switch.py` |
| mock robot end to end: no closure → v3, closure → decision, wait 3/7 days, env bounds, confirm_branch under v4, «تم» refused | `tests/test_renewal_v4_flow.py` |
| Postgres (integration) | `tests/test_renewal_v4_pg.py` |
| manual reply and closure decision: every 401/403/404/409/422, conflict, one transaction, robot's closure → transfer / cancel, task view fields | `tests/test_masar_closure.py` |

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
