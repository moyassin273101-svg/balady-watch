# Demo: the robot operator's run button, and the `/robots` guidance panel (spec)

| | |
|---|---|
| Status | backend fix (demo data) done; the guidance panel on `/robots` is a spec for the frontend session |
| Last updated | 2026-12-17, `feat/backend-demo-triggers` (§6, the situation robots); 2026-12-15, `fix/backend-demo-robots` |
| Owners | backend: backend session · web: frontend session |
| Design | owner 2026-12-15 (demo blocker): robot.operator saw nothing to run |

## 1. What was wrong (reproduced with Playwright, local demo, provider mock)
Signed in as `robot.operator@deraah.test`:
- `/robots` listed the robots (4 Balady definitions, `Balady_License`, mock, active) and the
  account with its operator: the registry, the permission (`robots:run`) and the operator
  link were all correct. `/admin/robots` (admin) listed the same definitions.
- **No case was waiting at a robot step.** `demo-seed` drove every staged case past or short
  of the robot steps, and the button «تشغيل الروبوت» exists only on a case whose current step
  is a robot step. Result: no button anywhere (screenshot 01; the case page had none).
- `/robots` shows «Robot JS غير متاح» as a red line with one sentence, and nothing says that
  mock needs no UiPath. To the operator it reads as "broken" (see the spec in §5).

Not a cause: the robot definitions, case triggers, `can()` mapping and the provider setting.

## 2. The fix
`demo-seed` stages one more case: **HAS-002** (فرع المبرز) waits at step 3 «الدخول وتقديم طلب
التجديد» (robot). Idempotent like the rest of the seed; local only (the seed refuses anything
else). Test: `tests/test_demo_seed.py::test_the_robot_operator_has_a_run_button_right_after_seeding`
(4 active mock definitions on `Balady_License`, the button for the operator only).

## 3. Steps for the owner (local demo)
1. `powershell -File scripts/infra.ps1 up`, then `python cli.py demo-users --yes` and
   `python cli.py demo-seed --yes` (stop the worker first), then the API, the worker and the
   web as in `docs/DEMO_SCRIPT.md`.
2. Sign in as **`robot.operator@deraah.test`**.
3. Open «الحالات» and the case **BW-CASE-000002, فرع المبرز (HAS-002)** (`/cases/2`).
4. Scroll to the card «الروبوت» under «نشاط الوكيل»: the button **تشغيل الروبوت** is there
   (screenshot 02). Press it: the mock robot submits the request, the steps move live and the
   Nafath task opens for the licensing manager (screenshot 03).
5. The button is pressed once per seed (the step is then done). `demo-seed` brings it back.

With provider mock nothing from UiPath is needed. «Robot JS غير متاح» on `/robots` is expected
in that mode.

## 4. Screenshots (invented demo data, `@deraah.test`)
- `demo-robots/01-before-robots-page-operator.png`: `/robots` as the operator before the fix.
- `demo-robots/02-after-case-run-button.png`: HAS-002 with the run button.
- `demo-robots/03-after-pressing-run.png`: after pressing it.
- `demo-robots/04-admin-robots.png`: `/admin/robots` as admin.

## 5. Spec for the frontend session: the connection panel on `/robots`
The data is already there: `GET /robots/diagnostics` gives `robots[].provider`
(`mock` | `uipath`), and `useRobotJsCheck()` gives the Robot JS state and the process names.
No API change is needed.

A panel «الاتصال بـ UiPath Assistant» at the top of `/robots`:
- **Every active robot is `mock`:** one calm (not red) line: «وضع المحاكاة — لا يحتاج UiPath».
  Hide the Robot JS error in this mode.
- **Any robot is `uipath`:** three rows, each ✓ or ✗:
  1. «إضافة Robot JS» detected or not.
  2. «UiPath Assistant» connected or not.
  3. «العمليات التي يراها Assistant»: the process list; mark a robot whose `process_name` is
     not in it («العملية غير منشورة على هذا الجهاز»).
- **When not detected,** numbered steps:
  1. ثبّت UiPath Assistant وأضف إضافة Robot JS.
  2. افتح هذه الصفحة ووافق على طلب الإذن للعنوان `localhost:3000`.
  3. سجّل الدخول في Assistant بحساب UiPath الخاص بك، ثم اضغط «إعادة الفحص».
- A «إعادة الفحص» button that runs the check again.
- Also for the operator: a list «حالات تنتظر تشغيل الروبوت» (cases whose current step has
  `can_run_robot`) would save the search through «الحالات». That needs a small API (a
  follow-up, listed in `docs/REVIEW_BACKLOG.md`).
- On the case page the card «الروبوت» is below the fold at 1280×720; consider moving it up
  when the current step is a robot step.

## 6. The situation robots (2026-12-17, `feat/backend-demo-triggers`)
`demo-seed` also links the Balady situations through `case_triggers.update` (audited, actor
`cli`): suspended → `balady_suspension_lift` with `balady_lift_suspension` («روبوت رفع
الإيقاف»), cancelled → `balady_reissue` with `balady_reissue_license` («روبوت إعادة
الإصدار»). Both robots are created like the renewal's four (`robot_registry.create_definition`,
mock provider, process `Balady_License`, active) when missing. Civil Defense has no situation
template, so its status change stays alert-only. Scene: `docs/DEMO_SCRIPT.md` §4.1. Tests:
`tests/test_demo_triggers.py`.
