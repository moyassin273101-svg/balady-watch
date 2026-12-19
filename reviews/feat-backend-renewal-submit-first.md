# Review: feat/backend-renewal-submit-first

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...e48674a364c2 on 2026-12-19 19:30._

### Verdict
changes requested

### Findings
1. **[major]** `web/src/types/api.d.ts:1587` — rule 6.1: the regenerated contract adds `in_renewal` to `BandCounts` and `expiry_not_updated` to `ActionItem.reason` (`api.d.ts:1303`), but the hand-written web code has exhaustive maps that are now incomplete: `BAND_STYLE: Record<LicenseBand, ...>` in `web/src/components/dashboard/band-style.ts:8` lacks `in_renewal`, `REASON_CLASS: Record<ActionReason, string>` in `web/src/components/dashboard/action-list.tsx:19` lacks `expiry_not_updated`, and the `BandCounts` fixture `emptyCounts` in `web/src/lib/license-dashboard.test.ts:9` lacks `in_renewal`. `pnpm typecheck` / `next build` therefore fails and turns the required `Web (lint + build)` check red (and at runtime the new reason/band would render without a class/label until the frontend PR). Fix: have the frontend owner update those records, the band helpers/labels (`LICENSE_BANDS`, `CARD_ORDER`, `bandOf`, `isBand`, Arabic labels) and the test fixture in the same release, and do not merge until `Web (lint + build)` is green. The backend cannot edit these `web/` files itself, so raise a request to the web owner.

2. **[minor]** `app/services/robot_guards.py:104` — rule 1.1: `submit_blockers()` only checks the step key and trigger; after the `submit_renewal` robot has finished `done`, the task is still open (`checking`, or `rejected` before the engine's handoff) and `engine._step()` still calls `dependency_guard()` (`app/services/engine.py:240`). If the Civil Defense certificate expires or is edited after submission, the guard hands an already-submitted step to a person with the reason «لا يُشغَّل روبوت تقديم التجديد...» (misleading), overwrites `check_result` and prevents the agent check. Fix: make `submit_blockers()` return `[]` (or `dependency_guard()` return `None`) when the case/asset already has a done `submit_renewal` run or is `in_renewal`; the guard should only act before submission.

3. **[minor]** `app/services/action_list.py:67` — rule 1.1: rank 7 `expired_in_case` does not exclude `marked` assets, while rank 0 (`expiry_not_updated`) shows every marked, unblocked asset. A marked asset whose old expiry date has passed and that has an open non-expiring case (e.g. a suspension case left open when the status was set back to `active`) matches both ranks and appears twice with an inflated total. Fix: add `~marked` to the rank 7 condition (ranks 1 and 2 already do this).

4. **[minor]** `app/services/expiry_missing.py:31` — rule 1.1: `engine.close_case()` calls `expiry_missing.mark()` before setting `case.state = "closed"`; `mark()` calls `renewal_status.restore_status()`, which writes `case_state` into the `asset.renewal_ended` audit row with the pre-close state (e.g. `in_progress`), not the `closed` state the case takes in the same transaction. The append-only audit record is therefore misleading. Fix: set the case's closing state before `expiry_missing.mark()` (or pass the closing state to `restore_status`) so the audit row records `closed`.

5. **[minor]** `app/services/seed.py:219` — rule 1.1: `_wait_on_first()` only sets `case.state` when an assignee exists, so `BRD-006` (v3's first step is robot `submit_renewal`) stays `open` instead of `in_progress`; the engine has the same gap because `open_case()` pre-creates the first task and `engine._step()` (`app/services/engine.py:226`) never calls `start_task()` for it. The old `detail["state"] == "in_progress"` assertion was deleted from `tests/test_agent_read_api.py:254-258` instead of addressing the state. Fix: move the case to `in_progress` when the first pre-created robot task is put to the operator (engine and seed) and restore/pin the test assertion; or explicitly pin and document `open` if that is the intended state.

6. **[nit]** `app/services/seed.py:201` — rule 1.1: for `RYD-001` the `submit_renewal` first task is set `done`, but its `check_result` becomes `{"ok": false, ...}` because an earlier demo decision is `rejected` (`seed.py:155-156`). A `done` task with a failed check and a rejected `read_documents` step contradicts the engine's invariants and shows confusing demo data. Fix: remove the rejected demo decision from `RYD-001`'s list or derive `check_result` consistently so a `done` submit step has `ok: true`.

### Notes
- The migration `0022_in_renewal`, new fields, tenant filters and audit rows are covered by `tests/test_renewal_submit_first.py` and `tests/test_expiry_missing.py`; the downgrade refusal while a license is `in_renewal` is documented and tested.
- `openapi.json`, `web/src/types/api.d.ts` and `web/src/schemas/generated/zod.gen.ts` are regenerated, and `docs/features/renewal-submit-first.md` matches the backend behaviour and test table.
- The `renewal_v2` fixture preserves the v2 template behaviour where tests exercise old mechanics; v3/v2 coexistence is tested.
- No secrets or customer data were found in the diff.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...440e4352f7aa on 2026-12-19 20:09._

### Verdict
approve with nits

### Findings
1. **[minor]** `app/services/robot_guards.py:75` — rule 1.1: the dependency guard is documented as applying "before the submission robot runs" (`docs/features/renewal-submit-first.md:58-62`, docstring `robot_guards.py:11-15`), but `next_definition` checks `submit_blockers(task)` before `needs_status_check`: after a launched `submit_renewal` run failed (unknown outcome, so the next run must be `check_status`), blocked dependencies make `next_definition` raise 409 for the status check too. `dependency_guard` (`robot_guards.py:117-120`) likewise ignores failed runs and hands that step to a person, so the status check never runs and a manual close sets `in_renewal` without knowing whether the failed submission reached the portal — contradicting the no-blind-re-submission rule (DECISIONS 2026-12-08, docstring `robot_guards.py:4-8`). Fix: resolve the definition before the blocker check — when `needs_status_check(session, task)` is true return the status-check robot and make `dependency_guard` return `None`, applying `submit_blockers` only when the next run really is the step's own submission robot; add a test for "failed submit run + blocked dependencies → status check still runnable".

2. **[minor]** `web/src/lib/license-dashboard.ts:13` — rule 2.4 / 6.1: the diff hand-edits `web/` outside the two generated outputs the backend may change (`web/src/lib/asset-status.ts`, `web/src/lib/license-dashboard.ts`, `web/src/components/dashboard/band-style.ts`, `web/src/components/dashboard/action-list.tsx`, `web/src/i18n/ar.json`, `web/src/lib/license-dashboard.test.ts`, `web/src/lib/branch-profile.test.ts`). The only authority is a line the backend session wrote itself (`docs/features/renewal-submit-first.md:94-102`, "owner exception, Mohamed 2026-12-19"); an agent cannot lift ownership, and the exception is not visible to this review. Fix: either move these edits to the frontend owner (request under "Requests to other owners") or have the owner confirm the exception on the PR. If the edits stay: add `"expiry_not_updated"` to the `reasons` list at `web/src/lib/license-dashboard.test.ts:91` (the test name says "every reason"), add an `in_renewal` case to the `bandOf` table, and account for the eighth card in the `xl:grid-cols-7` grid of `web/src/components/dashboard/status-cards.tsx:15`.

3. **[minor]** `app/services/renewal.py:53` — rule 1.1: `apply_new_expiry` unconditionally sets `asset.status = "active"`. If the authority suspended or cancelled the license while a renewal case was running (`asset_status.set_status` keeps the EXPIRING case alive and clears `status_before_renewal`), closing the case with a readable download date overwrites the authority's status with `active`, contradicting DECISIONS 2026-12-17 ("suspended / cancelled win") and `renewal_status.py:11-12`. Fix: set `active` only when the status is not `suspended`/`cancelled` (`renewal_status.AUTHORITY_STATUSES`); add a test for "suspended while case runs → close with readable expiry → still suspended".

4. **[minor]** `app/services/renewal_status.py:32-35` — rule 10.2 and 1.1: `_last_run_id` (used when `mark_submitted` is called without a run id, i.e. `handoff.close_handoff` and `agent_checks.pass_check`, line 49) picks the latest `done` run of the task regardless of action, so a hand-close after `request_found` escalates the step records the gate `check_status` run as `run_id` in `asset.in_renewal`, and any hand-close after a done submit run is non-null, contradicting the handoff's "`run_id` (null by hand)" (`docs/features/renewal-submit-first.md:68`). Fix: restrict the fallback to the submission run (`RobotRun.action == "submit_renewal"` and not a gate run) or pass `None` explicitly from `close_handoff`; cover the request_found → manual close path.

5. **[minor]** `app/services/action_list.py:94` — rule 10.2 and 1.1: `target` is `case` whenever `row.case_id` is set, and rank 0 seeds `case_id` from `_running_case()` (any running case of the asset, `action_list.py:55,62`). A marked license that later gets a running suspension/cancellation case therefore gets `target: {"type": "case"}` and the action list opens that case, while the doc and code promise "target: the asset" (`docs/features/renewal-submit-first.md:80-81`, `expiry_missing.py:7`); `tests/test_expiry_missing.py:63-71` asserts reasons only, not `target`. Fix: null `case_id` for the `expiry_not_updated` pick (or force the asset target for that reason in `_item`) and assert `target` in that test.

### Notes
- Round-1 findings are addressed: the guard ignores done/active runs, rank 7 excludes marked assets, `expiry_missing.mark` runs after the case is `closed` (audit `case_state` = `closed`), the seed puts BRD-006 `in_progress`, RYD-001's demo decisions are consistent, and the web maps build with `in_renewal`/`expiry_not_updated`.
- Checked: migration `0022_in_renewal` columns and downgrade refusal (tested), tenant filters on the new queries/audit rows, `in_renewal` rejected on `POST /assets/{id}/status` (422), band order and list/card equality, Arabic MSA copy, no secrets or customer data in the diff.
- `docs/DECISIONS.md` has the 2026-12-17 entry but no 2026-12-19 entry for the "renewal without a readable expiry" rule that both the feature doc and `expiry_missing.py` cite; consider adding it.
- The audit screen will show raw codes for the four new audit actions (`asset.in_renewal`, `asset.renewal_ended`, `asset.expiry_not_updated`, `asset.expiry_updated`): `web/src/i18n/ar.json` `audit.actions` has no labels for them and `audit-labels.ts` falls back to the action name.
- `change-under-review.diff` was not in the tree, so this round was done from the branch files; the PR's "MCP verification" and "Security review (Claude, extra layer)" sections and the owner exception still need checking on GitHub.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...ada04424a415 on 2026-12-19 20:28._

### Verdict
approve with nits

### Findings
1. **[minor]** `web/src/components/dashboard/status-cards.tsx:15` — rule §1.1: `CARD_ORDER` now has eight bands after this diff added `in_renewal` (`web/src/lib/license-dashboard.ts:16`), but the grid is still `grid-cols-2 … sm:grid-cols-4 xl:grid-cols-7` and the comment on line 11 still says "Seven cards". On `xl` screens the eighth card wraps onto a second row alone (7 + 1), so the dashboard's card row is misaligned at desktop widths. Fix: the frontend session (this file is outside the owner exception listed in `docs/features/renewal-submit-first.md` §5) changes the `xl` track count for eight cards (e.g. `xl:grid-cols-4 2xl:grid-cols-8` or `xl:grid-cols-8`) and updates the comment, or the item is logged in `docs/REVIEW_BACKLOG.md`.
2. **[minor]** `app/services/dashboard.py:126` — rule §1.1: `kpis()` counts `renewing` only for `l.status == "renewing"`, but the new flow sets the license to `in_renewal` when the `submit_renewal` step ends at case opening (up to 90 days out), while the legacy daily check (`app/services/checks.py:51`) only flips `active` → `renewing`; once a license is `in_renewal` it is never counted. The Streamlit dashboard's "قيد التجديد" KPI therefore drops to 0 for every license handled by the new pipeline, even though the diff added the `in_renewal` label to `STATUS_AR` (line 35). Fix: count `l.status in ("renewing", "in_renewal")` in `kpis()` (a bug fix, allowed on the frozen `dashboard/`), or record it in the backlog.
3. **[nit]** `web/src/lib/license-dashboard.ts:15` — rule §1.1: the comment "valid first, then by days, then the blocked" no longer describes line 16, where `in_renewal` sits between `d61_90` and `expired`. Fix: state where `in_renewal` goes (e.g. "then `in_renewal`, then expired and the blocked").
4. **[nit]** `docs/features/README.md:33` — rule §10.2: the new index row's Screens column says "none (the band and status come from the contract)", while `docs/features/renewal-submit-first.md` §5 records that this PR hand-edited six `web/` files (styles, band order, labels, tests) under the owner exception for the frontend session to review; the index hides those edits from a reader who only scans the table. Fix: mention the owner-exception web edits in the row (e.g. "no new screen; `web/` edits under owner exception, see §5").

### Notes
- Already parked in `docs/REVIEW_BACKLOG.md` (lines 40–43) and not re-reported: `audit.actions` in `web/src/i18n/ar.json` has no labels for `asset.in_renewal`, `asset.renewal_ended`, `asset.expiry_not_updated`, `asset.expiry_updated` (so the admin audit log falls back to the raw code), `next_definition` checking blockers before `needs_status_check`, `_last_run_id` possibly picking the `check_status` gate run, and rank 0 `expiry_not_updated` taking a running suspension case as target.
- Rechecked and found sound: migration `0022` refuses downgrade while any asset is `in_renewal` and mirrors the models; `expiry_missing.mark`/`clear` match the 2026-12-19 decision and the mark clears on both update paths (`renewal.apply_new_expiry`, `supersede`); `open_due_cases` blocks only new `expiring` cases for a marked asset while `suspended`/`cancelled` links still open; `bandOf`/`LICENSE_BANDS` match `app/services/bands.py` (expired before `in_renewal`); `renewed_status` keeps a suspended/cancelled status while taking the new date; `renewal_v2` fixture registration/unregistration does not leak; all touched code files and tests are within the size limits.
- `assets.assetStatus.renewing` and `in_renewal` both read «قيد التجديد» (`web/src/i18n/ar.json:212-213`); harmless while the legacy status is kept for the demo, but the two values become indistinguishable in the status column.
- Review covers only the attached diff; the PR's MCP/security-review sections and CI state are outside it.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...c68a3bb42fae on 2026-12-19 23:49._

### Verdict
owner approval

### Reason
Test-only fix after 3 AI rounds: the two Temporal integration tests run their v2 mechanics on the renewal_v2 fixture (they waited for complete_documents, which template v3 does not have)

### Approved commits
- c68a3bb test: the Temporal relay tests run their v2 mechanics on v2 (renewal_v2 fixture)

### Findings
None.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...a9badd80130b on 2026-12-20 00:16._

### Verdict
owner approval

### Reason
Test-only: the Temporal relay test's branch gets a valid civil-defense certificate, so the dependency guard lets the robot run (integration CI)

### Approved commits
- a9badd8 test: the Temporal relay test's branch has a valid civil-defense certificate (the dependency guard lets the robot run)

### Findings
None.
