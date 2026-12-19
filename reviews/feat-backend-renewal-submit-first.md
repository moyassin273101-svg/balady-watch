# Review: feat/backend-renewal-submit-first

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
