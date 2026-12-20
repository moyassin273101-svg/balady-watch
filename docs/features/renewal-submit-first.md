# Balady renewal: the robot submits first, and the status «قيد التجديد»

| | |
|---|---|
| Status | backend built (`feat/backend-renewal-submit-first`, PR 1 of 2; PR 2: the payment and the robot contract) |
| Last updated | 2026-12-20: the web asset list's status filter lists «قيد التجديد» once |
| Owners | backend: Claude Code backend session · web: shows the new band and status from the contract |
| Design | `docs/DECISIONS.md` 2026-12-17 (owner); `docs/features/license-dashboard-api.md` (bands); `docs/rpa/BALADY_ROBOT_CONTRACT.md` |

## 1. Purpose and user story
- As a licensing manager, I want a renewal to reach the portal as soon as it opens, so the
  request is in before the license runs out. The case starts with the robot's submission;
  the agent's requirements check and the officer's documents step are gone from the template.
- As a manager on the dashboard, I want to see which licenses are already submitted
  («قيد التجديد»), so I do not chase them.
- Out of scope: the payment flow and the robot contract changes (PR 2).

## 2. Roles
Nothing new in `app/authz.py`. `in_renewal` is set by the system only.

| Role | Permissions used | Sees | May do |
|---|---|---|---|
| `robot_operator` | `robots:run` on the account | the run button on «الدخول وتقديم طلب التجديد» (step 1) | run the submission robot |
| `branch_officer` (the assignee), `licensing_manager` | `tasks:complete`, `tasks:complete_escalated` on the branch | the step handed to them by the dependency guard, with the reason | close it by hand (the license becomes in_renewal) |
| everyone with `assets:read` | | the band and status `in_renewal` «قيد التجديد» | nothing: `POST /assets/{id}/status` refuses it (422) |

## 3. API endpoints
Additive only (`openapi.json`, `web/src/types/api.d.ts`, `web/src/schemas/generated/zod.gen.ts`
regenerated):

| Method and path | Change |
|---|---|
| `GET /api/v1/dashboard/licenses` | `LicenseBand` gains `in_renewal`; `BandCounts` gains `in_renewal` |
| `GET /api/v1/assets?band=in_renewal` | the same rule as the card (`app/services/bands.py`) |
| `GET /api/v1/assets?status=in_renewal` | the status filter (a string) finds it |
| `GET /api/v1/licenses?status=` | the legacy `LicenseStatus` enum gains `in_renewal` |
| `GET /api/v1/dashboard/actions` | `ActionReason` gains `expiry_not_updated` (rank 0) |
| `POST /api/v1/assets/{id}/status` | unchanged: `in_renewal` is not in `ManualStatus` → 422 |

## 4. Data touched
| Table / column | Change | Audit |
|---|---|---|
| `workflow_templates`, `template_steps` | `balady_renewal` **v3** written by `ensure_template` on first use; v2 is deactivated | |
| `assets.status` | new value `in_renewal` (no check constraint on the column: `docs/REVIEW_BACKLOG.md`) | `asset.in_renewal`, `asset.renewal_ended` (actor `system`) |
| `assets.status_before_renewal` | new column (migration `0022_in_renewal`); the status before in_renewal | |
| `assets.expiry_update_due_at`, `alerts` | new column (0022): renewed without a readable expiry; a critical alert | `asset.expiry_not_updated`, `asset.expiry_updated` |

**Template v3** (`app/portals/adapters/balady.py`): 1 `submit_renewal` (robot), 2
`nafath_approval`, 3 `approve_fees`, 4 `pay_sadad`, 5 `verify_payment`, 6 `track_request`,
7 `download_license`, 8 `close_case`: v2's order without its first two steps.

**Running cases keep v2.** A case points at the template row it opened with
(`cases.template_id`); a new version deactivates the old row but never rewrites it, and the
engine reads the case's own steps. New cases (the daily check at 90 days, a status link)
take the active row, v3. Tests of the v2 steps run on v2 through the `renewal_v2` fixture
(`tests/renewal_v2.py`).

**The dependency guard** (`app/services/robot_guards.py`): before the submission robot runs,
`rules.check_dependencies` (Civil Defense valid and not ending before Balady). A problem:
the engine hands the step to a person (branch officer, else licensing manager) with the
Arabic reason, on the live panel too (`dependency_guard`), and the run button is refused
(409, `next_definition`). It does not act on a step whose run is already open.

**`in_renewal`** (`app/services/renewal_status.py`), in the transaction of the change:

| When | Then |
|---|---|
| the `submit_renewal` step ends: its robot run finishes `done` (`robot_guards.after_finish`), the agent passes it (`agent_checks.pass_check`), or a person closes it by hand (`handoff.close_handoff`) | `in_renewal`, the old status kept; audit `asset.in_renewal` with `case_id`, `run_id` (null by hand), `task_id` |
| the license is suspended or cancelled | that status wins: it never becomes in_renewal, and `set_status` replaces in_renewal (the kept status is cleared) |
| the renewal case is cancelled or closed by a new license (`supersede._end_case`), or moved to it | the old status comes back; audit `asset.renewal_ended` |
| the new license is downloaded (`renewal.apply_new_expiry`) | same license, new expiry, `active` (no new version); a license suspended or cancelled meanwhile keeps that status and takes the new date (`renewal_status.renewed_status`) |

There is no "failed" case state today: a case ends `closed` or `cancelled`. A future end
without renewal must call `renewal_status.restore_status`.

**A renewal without a readable new expiry** (owner 2026-12-19; `app/services/expiry_missing.py`):
the download robot's date cannot be read (missing, Hijri, garbled). The case still closes;
the license takes its previous status back and keeps its old date, and is **marked**
(`assets.expiry_update_due_at`, migration 0022): a critical alert «تم التجديد ولم يُحدَّث
تاريخ الانتهاء» (audit `asset.expiry_not_updated`), the action list's first item
`expiry_not_updated` (target: the asset), and **no new renewal (`expiring`) case** for it
while marked, so the robot never submits the same renewal twice. A suspension or
cancellation still opens its own case. The mark goes away by itself when the expiry is
updated: a new license uploaded or imported supersedes this one (`supersede`, the call of
intake, import and master import), or a later readable date (`apply_new_expiry`); audit
`asset.expiry_updated`. The fuller fix (the case waits on a person's "update the expiry"
task with the downloaded document) is in `docs/REVIEW_BACKLOG.md`.

**Bands** (`app/services/bands.py`): cancelled > suspended > expired > **in_renewal** >
d0_30 > d31_60 > d61_90 > valid. An expired license stays `expired` even when in_renewal.
The action list adds no item: an expired one with a running case is `expired_in_case`.

## 5. UI screens and states
**Web changes (owner exception, Mohamed 2026-12-19, this PR only):** the backend session
edited `web/` beyond the generated outputs, because the new enum values broke the web's
exhaustive maps. Only these, for the frontend session to review after the demo:
`src/lib/asset-status.ts` (`in_renewal` in `ASSET_STATUSES` and its style),
`src/lib/license-dashboard.ts` (`LICENSE_BANDS`, `CARD_ORDER`, `bandOf`),
`src/components/dashboard/band-style.ts` (the `in_renewal` colour),
`src/components/dashboard/action-list.tsx` (the `expiry_not_updated` colour),
`src/i18n/ar.json` (three labels), and the counts of `src/lib/branch-profile.test.ts` and
`src/lib/license-dashboard.test.ts`.

**Asset list status filter (frontend session, 2026-12-20, after #111):** the «الوضع» filter
showed «قيد التجديد» twice (`renewing` and `in_renewal`). It now offers `FILTER_STATUSES`
(`src/lib/asset-status.ts`): every status but `renewing`. An old `renewing` row still shows
«قيد التجديد» with the in_renewal colour; `ASSET_STATUSES` and `ar.json` keep it.

## 6. Tests that prove it
| What | Test |
|---|---|
| Renewed without a readable expiry: marked, alert, first in the action list, no second renewal case, a suspension still opens, the mark lifted by a new license or a readable date | `tests/test_expiry_missing.py` |
| v3 first step; a v2 case keeps v2; robot success → in_renewal with audit; by hand → in_renewal; the guard refuses and hands off; cancel restores; suspended wins; nobody sets it (422, sheet); expired stays expired, band list = card, status filter, other tenant not counted; downgrade refuses | `tests/test_renewal_submit_first.py` |
| The demo on v3 (HAS-002 at the robot with its button, JED-014 handed off by the guard, RYD-001 escalated at the fees) | `tests/test_demo_seed.py`, `tests/test_demo_driver.py` |
| Band order | `tests/test_dashboard_api.py` |
| Web: the status filter lists «قيد التجديد» once (no `renewing`); an old `renewing` row keeps its label and colour | `web/src/lib/asset-status.test.ts` |

## 7. Security notes
- Only the system sets `in_renewal`; the manual statuses and the master sheet's mapping do
  not contain it (tested). The audit rows name the case and the run.
- The guard runs on the server: hiding the button is not the control.
- Every query stays tenant-filtered (the dashboard and list use the existing scoped queries).

## 8. Known limits and follow-ups
- `renewing` (the old daily check's status) stays until after the demo
  (`docs/REVIEW_BACKLOG.md`); no new code sets it.
- No check constraint on `assets.status` (backlog).
- The license becomes in_renewal when the robot reports `done`, before the agent's check of
  its output (owner: any end of the step). A check that hands the step to a person leaves
  it in_renewal; the person's close confirms it.
- A v2 case's `submit_renewal` (its step 3) also gets the guard and in_renewal.
- A person who closes a guarded step by hand makes the license in_renewal (owner): the
  close note is the record of the manual submission.
