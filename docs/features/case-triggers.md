# Case triggers (which case and robot run for which license situation)

| | |
|---|---|
| Status | built (backend part a, and the admin screen in web) |
| Last updated | 2026-12-14: `feat/backend-case-triggers`; admin screen `feat/web-case-triggers` (§5), checked in a browser as `admin` and `licensing.manager` |
| Owners | backend: backend session · web: frontend session |
| Design | `docs/DECISIONS.md` 2026-12-14 (owner: the link is the admin's, not code); `docs/rpa/BALADY_ROBOT_CONTRACT.md` §0, §2, §4 (reserved actions) |

## 1. Purpose and user story
A license can be in one of three **situations**: `expiring` (90 days or fewer left, today's
renewal), `suspended`, `cancelled`. Two more belong to its municipal violations,
`unpaid_fine` and `objection` (2026-12-31, `violations.md`): a person's button opens their
case, never the platform, and their templates have no robot step. Each situation of a license kind opens its own case type.
The situations and the case templates are code (reviewed); **which** template runs, with
which robot, and whether a case opens at all is a row the tenant's admin manages.

- As an admin, I choose per license kind and situation the case template and the robot, and
  switch the link on or off, so that a new robot or procedure needs no code change.
- As a licensing manager, when a license is suspended I get a "lift suspension" case, with
  the portal step done by the linked robot or handed to me when no robot is linked.

Out of scope here (part b, a later PR): what happens to a **running renewal case** when the
license becomes suspended (`on_suspend_running_renewal`: keep both / pause / ask). Until
then both cases run.

## 2. Roles

| Role | Permissions used (`resource:action`) | Sees | May do |
|---|---|---|---|
| admin (tenant-wide grant) | `case_triggers:manage` | every link of the tenant | change template, robot, enabled |
| every other role, and an admin with a region or branch grant | none | nothing (403) | nothing |

Opening the case itself needs no extra permission: it follows the status change
(`assets:update`, `docs/features/license-intake.md`) or the daily check.

## 3. API endpoints

| Method and path | Guard | Request (params / body schema) | Response schema | Notes |
|---|---|---|---|---|
| `GET /api/v1/admin/case-triggers` | `require_global("case_triggers", "manage")` | none | `list[CaseTriggerOut]` | one row per kind and situation that has a template; missing rows are created with the defaults. Each row carries its allowed `templates` and the compatible active `robots` |
| `PATCH /api/v1/admin/case-triggers/{trigger_id}` | same | `CaseTriggerPatch` (`template_key`, `robot_definition_id`, `enabled`; only the fields sent change; unknown fields refused) | `CaseTriggerOut` | `robot_definition_id: null` removes the robot; a new `template_key` without a robot clears the robot. No create, no delete |

Also changed (additive): `CaseOut.trigger` on the case list and detail; the robot action
lists gain `lift_suspension` and `reissue_license`; `GET /admin/robot-steps` lists the robot
step of the two new templates, so a robot for them is added in the existing robot registry.

**Errors**

| Status | When | `detail` |
|---|---|---|
| 401 | no, bad or expired token | standard |
| 403 | not a tenant-wide admin | standard |
| 404 | the link is missing or another tenant's; the robot id is missing or another tenant's | «هذا الربط غير موجود» / «هذا الروبوت غير موجود» |
| 422 | a template outside the allow-list of that kind and situation; a disabled robot; a robot of another step, action or portal account; a robot on the renewal link; `null` for `template_key` or `enabled`; an unknown field | Arabic sentence per case |

## 4. Data touched

| Table | What |
|---|---|
| `case_triggers` (new, migration 0020, `TenantScoped`) | `asset_kind`, `trigger`, `template_key`, `robot_definition_id` (nullable), `enabled`, `updated_by`, `updated_at`; unique (`tenant_id`, `asset_kind`, `trigger`) |
| `cases` | `trigger` (existing rows: `expiring`) and `robot_definition_id`: the situation and the robot the case started with. One running case per asset **and situation** (index `uq_cases_active_asset_trigger`, was per asset) |
| `robot_definitions`, `robot_runs` | the action check accepts `lift_suspension`, `reissue_license` |
| `workflow_templates`, `template_steps` | `balady_suspension_lift` and `balady_reissue` are written on first use |
| `audit_log` | `case_trigger.update` (before/after), `case.open` (now with `trigger`, `robot_definition_id`), `task.skip` |

Default rows (created on first use, not by the migration): `expiring` → the kind's renewal
template, **enabled**; `suspended` and `cancelled` → their template, **disabled**, no robot;
`unpaid_fine` and `objection` → their template, **enabled** (nothing opens by itself).
A deploy therefore changes nothing.

**Behaviour** (`app/services/case_opening.py`, `case_triggers.py`, `engine.py`):

- A license becomes suspended or cancelled (`POST /assets/{id}/status`): the critical alert
  fires as before; if the link is enabled, the case opens in the same transaction. The daily
  check opens the same cases for licenses already in that status (a link enabled later, a
  future robot feed), and renewals as before.
- No row, a disabled row, or a template no longer offered: no case, the alert only.
- Robot step: the linked robot serves it. No robot linked, or the robot is disabled when the
  step is reached: the step is `skipped` with an Arabic note on the timeline
  («لا يوجد روبوت مفعَّل مربوط بهذه الخطوة…») and the next step, a person's, starts.
- A link change reaches new cases only: a running case reads `cases.template_id` and
  `cases.robot_definition_id`.
- The renewal link keeps using each step's robot from the robot registry; a robot cannot be
  linked to it (422).
- Saving a new license version (supersede) settles only the renewal case; while a
  suspension-lift or reissue case runs it is refused (409).
- Closing a suspension-lift case does **not** set the license back to active: the status
  changes only through the status endpoint.

## 5. UI screens and states
Built by the frontend session (`feat/web-case-triggers`): route `/admin/case-triggers`,
menu entry «ربط الروبوتات بحالات الرخص». Files: `web/src/app/admin/case-triggers/`
(`case-triggers.tsx` the table, `trigger-row.tsx`, `use-trigger-row.ts`,
`confirm-change-dialog.tsx`) and `web/src/lib/case-triggers.ts` (what a row offers, what
is sent, the before/after lines).

- **Who:** the menu entry and the page need `can(permissions, "case_triggers", "manage")`
  (the admin's `*:*`); everyone else gets the shared no-permission page and the list is
  never requested. Convenience only: the API answers 403 on its own.
- **Table** from `GET /admin/case-triggers`, a row per `asset_kind_ar` × `trigger_ar`:
  template (the row's `templates`), robot, enabled (switch, with «لا تُفتح حالة لهذا الوضع،
  ويصدر التنبيه فقط» when off), last change (`updated_by`, `updated_at`, or «لم يُغيَّر بعد»).
- **Robots:** only the row's `robots` (the API lists active, compatible ones) whose
  `template_key` is the chosen template, plus «بدون روبوت». Choosing another template drops
  a robot that does not serve it. A template without a robot step (renewal) shows no select:
  «روبوتات هذا القالب تُحدَّد في إدارة الروبوتات» with the link.
- **Every change is confirmed.** A changed row is tinted and gets «حفظ» and «تراجع». «حفظ»
  opens «تأكيد التغيير»: the kind and situation, and a table of each changed field with its
  value before and after; nothing is sent before «تأكيد الحفظ». The `PATCH` carries only the
  changed fields (with a new template the robot is always sent). Rows are saved one by one.
- **Case screens:** a case opened by a suspension or cancellation shows «حالة رفع إيقاف» /
  «حالة إعادة إصدار» beside the license kind on the board, the table and the case page
  (`CaseTypeBadge`, by `trigger`); a renewal shows nothing; an unknown value is shown as sent.
- **Robot registry form:** the action list gained «رفع الإيقاف» and «إعادة الإصدار».

| State | What the user sees |
|---|---|
| Loading / list failed | the shared loading text / the error state with «إعادة المحاولة» |
| No kind has templates | «لا توجد أنواع تراخيص لها قوالب حالات.» |
| Not an admin | the shared «ليست لديك صلاحية لعرض هذه الصفحة»; no menu entry |
| No active robot for the step | «لا يوجد روبوت مفعَّل لهذه الخطوة (step)» with a link to the robot registry |
| Linked robot disabled (`robot_usable: false`) | the select shows «روبوت غير مفعَّل» and «الروبوت المربوط غير مفعَّل: سينفّذ أحد الموظفين هذه الخطوة.» |
| A choice the row does not offer | the message next to the row; «حفظ» disabled; no request |
| 422 / 404 / 429 on save | the API's Arabic `detail` next to the row; the dialog closes and the choices stay |
| Saved | the row shows the new values and the new last change; its buttons go |

**Browser check (2026-12-14).** Local stack, production build, invented data only (two
test robots added through the local API; the test branch of the license-intake check).
Screenshots in `case-triggers/`:
- `admin`: the table with the defaults (`01`); a changed row (`02`); the confirmation with
  before and after (`03`), no request before it and none after «رجوع»; the saved row, the
  request body being only `robot_definition_id` and `enabled` (`04`); a robot disabled
  between choosing and confirming: 422 and its sentence next to the row (`05`); the linked
  robot disabled in the registry: the warning (`06`). Each row offered only the robot of
  its own step. A license suspended afterwards opened a case shown as «حالة رفع إيقاف» on
  the cases list (`07`) and the case page (`08`).
- `licensing.manager`: no menu entry, the no-permission page, no request for the list
  (`09`); the API answered 403 to both routes with that user's token.

## 6. Tests that prove it

| Test file | What it proves |
|---|---|
| `tests/test_case_triggers.py` | defaults keep today's renewal; disabled → alert only; no robot → person's work; linked robot runs the step; robot disabled later; link change does not reach a running case; daily check; supersede refused; 403 for non-admins; every reference refused server-side; other tenant → 404; audit before/after; adapter rules |
| `tests/test_authz_matrix.py`, `tests/test_audit_api.py`, `tests/test_api_errors.py` | the routes are in the role matrix, the changing-route audit list and the error documentation |
| `tests/test_migrations.py` | 0020 upgrade equals the models, downgrade works |
| `web/src/lib/case-triggers.test.ts` | Web: only the robots of the chosen template are offered; a new template drops its robot; only changed fields are sent; a choice the row does not offer sends nothing; the before/after lines; the page and its menu entry only with `case_triggers:manage` |

## 7. Security notes
- Admin only, checked by the API (`require_global`); a region or branch admin is refused.
- Tenant isolation: rows and robots are read with `tenant_id`; another tenant's ids are 404.
- No mass assignment: `CaseTriggerPatch` forbids unknown fields; kind and situation of a row
  never change; the template comes from an allow-list in code; the robot must be active and
  fit the template's robot step, action and portal account.
- Every change is in `audit_log` with before and after; a skipped robot step is audited.

## 8. Known limits and follow-ups
- Part b: `on_suspend_running_renewal` (keep both / pause renewal / ask), new case states.
- No robot implements `lift_suspension` / `reissue_license` yet: the contract version stays
  3 until the first robot PR for them. The agent's check of such a robot's result is part of
  that PR.
- Web: after a refused save the row keeps the offers it was loaded with (a robot disabled
  meanwhile stays listed until the page is reloaded). The robot registry form can add a
  robot only when Robot JS lists its process; the step is named by its key in the hint.
- Only the Balady adapter has the two templates; kinds without an adapter have no rows.
- A robot disabled while its step waits is noticed the next time the case is stepped.
- A reissue case does not create the new license: the person saves it through license intake
  after the case is closed.
