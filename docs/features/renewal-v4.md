# Balady renewal v4 (Masar clearance before the submission)

| | |
|---|---|
| Status | backend in progress: PR 4a built (template, per-tenant switch, waiting stages); PR 4b next (manual Masar reply, closure decision) |
| Last updated | 2026-12-22, PR 4a (`feat/backend-renewal-v4`) |
| Owners | backend: Claude Code backend session · web: frontend session |
| Design | [`renewal-v4-design.md`](renewal-v4-design.md) §a, §b, §e; robots: [`masar-batch.md`](masar-batch.md), `docs/rpa/MASAR_ROBOT_CONTRACT.md` |

## 1. Purpose and user story
As an admin, I switch a tenant's Balady renewal to v4, so that every new renewal case first
asks Masar for an eviction clearance: no closure → v3's steps unchanged; closure → the
licensing manager decides to transfer or cancel the license. As a licensing manager, I see
how long a case has been waiting for Masar's reply, and I am alerted after 3 days and the
case is escalated after 7.

Out of scope in 4a: the manual Masar reply and the closure decision actions (PR 4b); web
screens (frontend session).

## 2. Roles

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| admin | `case_settings:manage` (`app/authz.py`) | the renewal version of each kind | switch v3 ↔ v4 |
| licensing_manager | `cases:read`, `tasks:*` (existing) | the waiting text on the reply step; alerts | the closure decision task is assigned to them (its action: PR 4b) |
| other roles | none new | | 403 on the switch |

## 3. API endpoints

| Method and path | Guard | Request | Response | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/renewal-versions` | `require_global("case_settings","manage")` | none | `list[RenewalVersionOut]` | kinds with more than one version |
| `PUT /api/v1/admin/renewal-versions/{template_kind}` | same | `RenewalVersionSet` (`version`, `extra="forbid"`) | `RenewalVersionOut` | audited; only cases opened afterwards |
| `GET /api/v1/cases/{case_id}`, `GET /api/v1/me/tasks` | existing | | `TaskOut.waiting_ar` (new, nullable) | «في انتظار إفادة مسار منذ N أيام» while the reply step waits |
| `POST /api/v1/tasks/{task_id}/complete` | existing | | | 409 on `masar_clearance_reply` and `closure_decision` (their own actions) |

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | |
| 403 | not an admin | |
| 404 | unknown kind, or a kind with one version | Arabic |
| 409 | v4 without the `masar_main` account or an active batch robot on each Masar step | Arabic, lists what is missing |
| 422 | unknown version, extra field | |

## 4. Data touched

| Table | Read / write | Scope applied | Audit action |
|---|---|---|---|
| `case_settings` (migration `0027`) | write | `tenant_id` from the principal / CLI | `case_settings.renewal_version` (refused ones: outcome `failed`) |
| `workflow_templates` | write (v4 created / reactivated) | tenant | |
| `tasks.sla_stage`, `alerts`, `notifications`, `agent_steps`, `cases.state` | write (waiting stages) | tenant of the case | none (alerts) |

## 5. UI screens and states (for the web PR)
web: to be filled by the frontend session. Needed:
- **Admin → settings**: renewal version per kind (`GET`/`PUT /admin/renewal-versions`):
  radio 3 / 4, the 409 detail shown as is (it lists the missing account / robots).
- **Case timeline and my tasks**: show `waiting_ar` under the reply step when not null.
- **Closure decision task** (`closure_decision`, outcomes `transfer` / `cancel`): hide «تم»;
  the form comes with PR 4b (`POST /tasks/{task_id}/closure-decision`).
- **Masar reply step** escalated: the manual reply form comes with PR 4b
  (`POST /tasks/{task_id}/masar-reply`).

## 6. Tests that prove it

| What | Test |
|---|---|
| template v4, approval-skip rule | `tests/test_renewal_v4_template.py` |
| switch: refusal 409 + audit, 403/404/422, new cases only, back to v3, other tenant, CLI | `tests/test_renewal_switch.py` |
| mock robot end to end: no closure → v3, closure → decision, wait 3/7 days, env bounds, confirm_branch under v4, «تم» refused | `tests/test_renewal_v4_flow.py` |
| Postgres (integration) | `tests/test_renewal_v4_pg.py` |

## 7. Security notes
The tenant comes from the principal (route) or the CLI, never the body; the body forbids
extra fields. Admin only (Casbin). The switch is audited, refused attempts too. No new
public route; the waiting stages run inside the step engine.

## 8. Known limits and follow-ups
- Waiting thresholds are calendar days from env (`MASAR_REPLY_ALERT_DAYS`=3,
  `MASAR_REPLY_ESCALATE_DAYS`=7), per the owner's PR 4 brief; the design's per-tenant
  business days are a follow-up.
- PR 4b: manual reply, closure decision (transfer / cancel).
