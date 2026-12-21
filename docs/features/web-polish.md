# Web polish: tab titles, who completed a step, robot account hint

| | |
|---|---|
| Status | built (web only) |
| Last updated | 2026-12-21, `feat/web-polish-small` |
| Owners | backend: none (no API change) · web: frontend session |
| Design | owner's small-polish list of 2026-12-21 |

## 1. Purpose and user story
- As anyone with several tabs open, I see the page's name first in each tab:
  «الحالات | متابعة التراخيص | درعة».
- As someone following a case, I see who completed each done step, not only who it was
  assigned to.
- As an admin adding a robot, I am told the portal account must already exist, and I am warned
  before saving when the step I chose does not belong to that account's portal (the robot
  would never run on it).

Out of scope: any API change; checking that the account exists (no list endpoint, see §8).

## 2. Roles
No permission changed. Each screen keeps its own page permission (`lib/page-permissions.ts`);
the API still refuses on its own.

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| every signed-in role | the page's own | the tab title; the timeline's «أنجزها …» on a case it may open | nothing new |
| admin (robot management) | `robots:manage` (unchanged) | the account hint and the step/account warning | save as before; the warning does not block |

## 3. API endpoints
None changed. Read only, as before:

| Method and path | Used for |
|---|---|
| `GET /api/v1/cases/{case_id}` | `timeline[].completed_by` (`TaskOut`, `Person`), already in `openapi.json` |
| `GET /api/v1/admin/robot-steps` | `account_key` of each step (`RobotStepOut`: the portal account of the step's template) |

## 4. Data touched
None.

## 5. UI screens and states

| Where | What the user sees |
|---|---|
| Every page's tab (`app/layout.tsx`, `lib/page-titles.ts`) | «&lt;page name&gt; \| متابعة التراخيص \| درعة»; the sign-in callbacks and not-found keep «متابعة التراخيص \| درعة». Names: the top bar's labels, «تفاصيل الحالة / الأصل / الفرع» for the detail pages, the upload and import pages' own titles. Server pages export `metadata`; the three client pages (`/assets`, `/robots`, `/admin/robots`) get it from a small `layout.tsx` that also passes the template on (otherwise `/assets/[id]` showed its name alone) |
| Case timeline (`app/cases/[id]/case-detail.tsx`, `lib/case-timeline.ts`) | a done step a person completed shows «أنجزها &lt;name&gt;» in place of the assignee; a step a robot or the system closed (`completed_by` null, e.g. the Nafath step) keeps the assignee's name; other steps unchanged. The helpers moved out of `case-detail.tsx` (169 → 127 lines) |
| «إضافة روبوت جديد» (`components/robot/robot-definition-form*.tsx`, `lib/robot-form.ts`) | under «مفتاح الحساب»: «يجب أن يكون حساب البوابة مسجّلًا مسبقًا». When a step is chosen and the account entered is not that step's portal account: a warning above «حفظ»: «الخطوة المختارة لا تتبع بوابة هذا الحساب، فلن يعمل الروبوت عليها. حساب البوابة لهذه الخطوة: …». It goes away when the account matches; saving is not blocked (the server decides). Not shown when editing (step and account are read-only there) |
| Asset status «renewing» | nothing left to change: no filter or list offers it since #116 (`FILTER_STATUSES`, `MANUAL_STATUSES`); its label and colour stay for old rows (owner, #116) |

**Browser check (2026-12-21, local stack, `admin`):** the titles of 19 pages read with
Playwright (`page.title()`), each «&lt;name&gt; | متابعة التراخيص | درعة»; case JBL-003: «أنجزها
نورة الشمري» (approval) and «أنجزها خالد الغامدي» (human), the Nafath step keeps «سارة
القحطاني»; the robot form warns for `civil_defense_main` on «submit_renewal» and stops
warning for `balady_main`. Console: only the UiPath Robot JS probe (`localhost:2323`) on the
robot pages, as before. Demo people and accounts are invented.

| Before | After |
|---|---|
| ![Case timeline before: done steps show only the assignee](web-polish/01-case-timeline-before.png) | ![Case timeline after: done steps a person completed show who completed them](web-polish/02-case-timeline-after.png) |
| ![New robot form before: no account hint and no warning](web-polish/03-robot-form-before.png) | ![New robot form after: the account hint and the step/account warning](web-polish/04-robot-form-after.png) |

## 6. Tests that prove it

| What | Test |
|---|---|
| The title template; every page under `app/` named in its `page.tsx` or layout; every name's key resolves to a string in `ar.json`; a layout keeps the template for the pages under it | `web/src/lib/page-titles.test.ts` |
| `completedBy` for a done step, empty for a robot or system close and for a step not done; the timeline state map | `web/src/lib/case-timeline.test.ts` |
| The step/account warning: the right account (also with two portals sharing a step key), another portal's account, empty fields, an unknown step | `web/src/lib/robot-form.test.ts` (`stepAccountMismatch`) |

## 7. Security notes
Look and wording only. No new input sent, route, permission or dependency. The warning reads
data the admin screen already loads; the API still validates the robot definition on its own.

## 8. Known limits and follow-ups
- **Needs backend:** checking that the portal account exists. `openapi.json` has
  `/admin/portal-accounts/{key}` but no list, so the form can only say the account must be
  registered. A list endpoint (or the accounts in `/admin/robot-steps`) would let the form
  offer a dropdown.
- **Needs backend (wording):** a UiPath process has no portal in the contract; the warning
  compares the account entered with the chosen step's account (`RobotStepOut.account_key`),
  which is what decides whether the robot runs (`definitions_by_step`).
- `completed_by` needed nothing from the backend: it is already in `TaskOut`.
