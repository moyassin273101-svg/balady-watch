# Review: fix/backend-today

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...03ec195878d8 on 2026-12-20 09:30._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `app/models/assets.py:77` (also `app/models/cases.py:68,113,155`, `app/models/robots.py:58,120,155,176`, `app/models/notify.py:51`, `app/models/intake.py:27,51`, `app/models/auth.py:38,71,88`, `app/models/agent.py:46,65`, `app/models/triggers.py:40`, `app/models/legacy.py:22`, `app/models/tenancy.py:15`) — rule §7 (Code rules, the new `docs/CODE_RULES.md` bullet) / §1.1: every model column default is still `default=datetime.utcnow`, a bare callable reference with no `()`, which ruff's `DTZ003` does not match (it flags calls only). So 19 columns still call `datetime.utcnow` at insert time and the rule sentence "ruff refuses `date.today()`, `datetime.utcnow()` and `datetime.now()` without tz" overstates what the gate enforces (if DTZ003 did match, the branch would be red). Behaviour is unchanged (naive UTC either way), so this is not a runtime bug. Fix: `from app.timeutil import utc_now` and `default=utc_now` in those models (zero-arg callable, evaluated at insert), or narrow the `docs/CODE_RULES.md` sentence to call sites and open a backlog line for the model defaults.

2. **[minor]** `tests/test_demo_driver.py:21` (`TODAY = riyadh_today()` at import) and `:49`; also `tests/test_demo_e2e.py:96` — rule §8.5 (tests pin dates, not the real clock) / §1.1: the seed and the assertion take the date as a module-level snapshot, while the code the test drives reads the clock again at execution time (`demo_driver.act` → `utc_now()`/`riyadh_date(at)` into the mock robot; `agents.renewal.run_check` → `riyadh_today(at)`). A run whose collection and execution straddle 21:00 UTC (Riyadh midnight) still sees two different dates and `assert case.asset.expiry_date == TODAY + timedelta(days=365)` fails — the same failing window moved from 00:00 to 21:00 UTC, only narrower. `tests/test_asset_versions.py:32`, `tests/test_import_api.py:25` and `tests/test_master_import.py:21` also snapshot at import, but they pass `today=DAY` explicitly, so they are only cosmetic. Fix: compute the date inside the test/fixture, and in the driver tests pin the clock end to end (`drive(..., at=...)`/`act(..., at=...)`, and `run_check(..., now=..., today=...)`) the way `test_engine_temporal._world` and `test_renewal_submit_first` already do.

3. **[nit]** `app/services/robots.py:84,247,342` and `app/services/users.py:102,148,208` — rule §7.5 / §2.2: replacing `from app.services.audit import Actor` with `audit.Actor` is unrelated import churn (the added `app.timeutil` import sorts fine after `app.tenancy`/`app.services.*` without touching `Actor`) inside a commit whose message is only about time. Fix: leave it out, or name it in the commit message.

### Notes
- All 40+ call-site replacements are behaviour-identical: `utc_now()` is `datetime.now(UTC).replace(tzinfo=None)` (`app/timeutil.py:13`), the same naive UTC `datetime.utcnow()` returned, and every touched service keeps its `now`/`at` override parameter, so pinned-time tests and callers are unaffected.
- I checked the files where an import was dropped (`tests/test_audit_api.py`, `tests/test_error_codes.py`, `tests/test_import_api.py`, `tests/test_import_hardening.py`, `tests/test_license_intake_pg.py`, `tests/test_asset_versions.py`, `tests/test_demo_driver.py`, `tests/test_demo_e2e.py`, `tests/test_engine_temporal.py`, `tests/test_api.py`, `tests/test_branches.py`) and the ones that kept `datetime`/`date` are still using it (`tests/test_license_intake.py:76-77`, `tests/test_case_stream.py`, `tests/test_master_import.py`); no dangling name left.
- `ruff` is pinned to `0.17.6` in `pyproject.toml` and the DTZ rules are selected without `preview = true`; if that pin still treats `DTZ*` as preview, lint errors out instead of checking — CI's lint job is the place to confirm.
- Branch name `fix/backend-today` and both commits (`fix:` then `chore:`, English, conventional) fit `AGENTS.md`.
- The PR body still owes the "MCP verification" and "Security review (Claude, extra layer)" sections (§9.1 and §10.3 of the checklist); "docs/backlog line closed" is the right handoff for a non-feature change (§10.1 N/A).
