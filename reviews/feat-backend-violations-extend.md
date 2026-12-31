# Review: feat/backend-violations-extend

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: opencode (opencode/deepseek-v4.1-flash-free); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...904250338d14 on 2026-12-31 11:38._

### Verdict
changes requested

### Findings
1. **[major]** app/services/violation_snapshot.py:126 — rule coderabbit: Question: Do `unpaid_fine(None, None)` and `repeated(None)` both return `False`? For every new violation, this call runs before `_apply` populates the monetary fields (app/services/violation_snapshot.py:123-127). `money_state` passes those unset fields directly to the helpers (app/services/violation_alerts.py:57-59). If either helper raises, `ingest` rejects the new violation as `invalid` (app/services/violation_snapshot.py:170-174). Check: Inspect both definitions in `app/violation_rules.py`. Confirm the two null-input results, then confirm that a valid snapshot with populated monetary fields still creates a new violation. The helper source was not supplied and could not be retrieved at the reviewed revision.
2. **[major]** alembic/versions/0032_violation_details.py:47 — rule coderabbit: Question: Does the supported downgrade procedure stop snapshot writers before these counts run? A concurrent snapshot could populate a new column after the counts return zero but before the column is dropped. The downgrade would then discard that value despite its stated data-preservation guarantee. Check: Inspect the downgrade procedure for writer quiescence or database locking. If neither exists, use two PostgreSQL sessions: pause the downgrade after these counts, commit a populated snapshot, then resume. Confirm that the downgrade refuses without removing the populated column.
3. **[major]** docs/rpa/SNAPSHOT_CONTRACT.md:112 — rule coderabbit: Question: Does a snapshot write and audit the company's CR when only `cr_number` is new? For example, an existing linked violation remains unchanged, its company has no CR, and the robot adds a valid CR. The checker places the CR in `Checked.cr_number`, not in the violation values (app/violation_rules.py:120-121). An unchanged-violation return could therefore skip the company update promised here. Check: Inspect the unchanged-item path in `app/services/violation_snapshot.py`. Submit this sequence and confirm that it writes `companies.cr_number` and one `company.cr_number` audit row in the same transaction. Repeating the item must write neither again.
4. **[major]** app/violation_rules.py:31 — rule coderabbit: Question: If a newer robot stores `invoice_no` and `notes`, does a later snapshot from an older robot preserve those values? This change adds both fields to `FIELDS`, but `_details` omits absent fields from `Checked.values` (app/violation_rules.py:109-116). The compatibility contract requires stored values to remain (docs/rpa/SNAPSHOT_CONTRACT.md:3-6). Check: Inspect the update loop in `app/services/violation_snapshot.py`. Store both fields, then submit the same clean item without them. Confirm that the update preserves both values rather than assigning `None` through a missing-key fallback.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...adeef58344be on 2026-12-31 11:41._

### Verdict
changes requested

### Findings
1. **[major]** app/services/violation_alerts.py:59 — rule coderabbit: Question: Do `unpaid_fine` and `repeated` accept unset values? For every new violation, `app/services/violation_snapshot.py:122-126` calls `money_state` before `_apply` fills the nullable fields. If either predicate compares `None` with a number, the exception reaches `app/services/violation_snapshot.py:170-174`, and ingestion rejects the item. Check: Inspect both predicates in `app/violation_rules.py`. Confirm that `money_state(Violation())` returns `(False, False)` and that an unpaid invoice with `fine_amount=None` does not raise. Null guards refute this concern. The predicate implementations were not supplied, and retrieval at the reviewed revision failed.
2. **[major]** app/violation_rules.py:113 — rule coderabbit: **Normalize all Unicode decimal digits before checking for national IDs.** A `notes` value containing a national-ID-shaped number in fullwidth digits passes both checks. `DIGITS` translates only Arabic-Indic and Persian digits, while both regexes match ASCII digits. Line 116 therefore adds the value to the trusted fields without a fault. Normalize Unicode decimal digits before both checks. Keep the original text only when the normalized text passes validation. This must also reject an ID embedded in surrounding text. The contract explicitly requires rejection “in any digits” at docs/rpa/SNAPSHOT_CONTRACT.md:101.
3. **[minor]** tests/test_violations_extend.py:228 — rule coderabbit: **Check the monetary response type before conversion.** Both assertions accept a JSON number because `float()` accepts numbers and strings. A regression that returns `unpaid_fines_total` as a number would pass these checks, although `web/src/types/api.d.ts:4815` declares a string. Assert that `unpaid_fines_total` is a string before comparing its value. Apply this check to both responses. Also applies to: 230-230 <!-- coderabbit-global-learning v1 gid=7a681623d1223da0 scope=practice -->

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...db7479cfa242 on 2026-12-31 11:47._

### Verdict
changes requested

### Findings
1. **[major]** app/services/violation_snapshot.py:131 — rule coderabbit: Question: Does `check_item` return a `Checked` object with `cr_number=None` when an otherwise valid snapshot item omits the new CR field? This attribute access runs for every fault-free item, including existing snapshot payloads without CR data. If the attribute is absent, `ingest` catches the exception, rolls back the violation, and returns an invalid verdict (`app/services/violation_snapshot.py:164-174`). Check: Inspect `Checked` and `check_item`. Ingest a previously valid payload without `cr_number` and confirm that it still succeeds. Confirm that CR data stays outside `checked.values`, because `_apply` assigns those values to `Violation` (`app/services/violation_snapshot.py:106-108`). The validation definitions were not supplied.
2. **[major]** app/services/violation_alerts.py:60 — rule coderabbit: Question: Do `unpaid_fine` and `repeated` accept unset model values and return `False`? For a new violation, `app/services/violation_snapshot.py:123-126` calls `money_state` before `_apply` sets the invoice status, fine amount, or repeat count. If either rule raises on `None`, ingestion rolls back the item and returns an invalid verdict. Check: Inspect `app/violation_rules.py`. Confirm that `unpaid_fine(None, None)` and `repeated(None)` return `False`. Also check ingestion of a new violation through this path. The rule implementations were not supplied and could not be retrieved.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

**Extra round (owner decision 2026-12-31):** round 4 of feat/backend-violations-extend, reviewer opencode - the three AI rounds are used and round 3 left two majors, both questions about app/violation_rules.py, which that reviewer could not read; the author ran the code and both concerns are refuted (cr_number defaults to None, the alert rules return False on unset values); the owner authorized this one round.

## Round 4

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...7cb98f5ae93d on 2026-12-31 12:02._

### Verdict
approve with nits

### Findings
1. **[minor]** app/violation_rules.py:79 — rule 1.1 (Correctness / edge cases): the national-ID refusal is applied to the five new text fields (`_details`, line 114) and to `license_no`, but not to `description`, which is the same kind of free text from the same robot details panel (up to 2000 chars). `Violation`'s docstring in `app/models/violations.py:6` still claims "No national ID is ever stored here", and §4 of SNAPSHOT_CONTRACT.md presents the ID rule as a property of the stored row. An ID-shaped number in `description` is still stored as sent. Fix: run `_is_national_id(text) or ID_INSIDE.search(_ascii(text))` on `description` in `_text` too (and on `municipality`/`regulation_item`), or state in `SNAPSHOT_CONTRACT.md` and the model docstring that those older free-text fields are exempt and why.

2. **[minor]** tests/test_migrations.py:358 — rule 8.1 (Tests): the 0032 refusal test only exercises the `companies.cr_number` branch. The refusal path for the five new `violations` columns (`_count(violations, sa.or_(...))` and the "N violation(s) hold a value in ..." message) is untested, so a broken `or_`/`is_not(None)` count on `violations` would ship silently even though the migration's own docstring makes that its main guarantee ("it stops with the counts"). Fix: in the same test, insert one `violations` row with e.g. `invoice_no` set (needs `tenant_id`, `violation_no`, `needs_review`, `first_seen_at`, `last_seen_at`), assert the downgrade raises with "1 violation(s)" and that the columns remain, then clear and downgrade.

3. **[minor]** docs/features/violations.md:57 — rule 10.2 (Feature handoff matches the diff): the first Alerts bullet still says "First import: one summary alert (total, unlinked, needs review) ... No `new` or `review` alerts". After this diff the summary counts five things (`total`, `unlinked`, `review`, `unpaid`, `repeat` — `SUMMARY_AR`) and suppresses four topics (`new`, `review`, `unpaid_fine`, `repeat`). The third bullet explains the new topics, but the list in the first bullet is now wrong. Fix: "(total, unlinked, needs review, unpaid fines, repeated) ... No `new`, `review`, `unpaid_fine` or `repeat` alerts".

4. **[nit]** docs/rpa/SNAPSHOT_CONTRACT.md:84 — the table of "Text limits" puts `cr_number` at 16, while §4:102 says any `cr_number` that is not 10 ASCII digits is a `cr_unreadable` fault. For 11–16 characters the item is kept for review; at 17+ characters `check_item`'s limit loop raises `Invalid` and the **whole item is dropped** as `invalid` (`app/violation_rules.py:55-58`). A robot sending a 20-char CR loses the violation instead of getting it stored for review. Fix: document the two outcomes (limit → `invalid` item, other non-10-digit → `cr_unreadable`), or treat an over-long `cr_number` as `cr_unreadable` only.

5. **[nit]** app/services/violation_alerts.py:69 — for a violation first seen on a later run already unpaid or repeated, `unpaid_fine`/`repeat` are inserted before `new`, so an alert list ordered by id shows the fine/repeat row above "مخالفة بلدية جديدة". Fix: emit the `new` alert first, then the two state alerts.

6. **[nit]** CLAUDE.md:27 — still reads "alembic/ migrations (0001 → 0031)"; the diff added 0032 and updated `docs/LAYOUT.md` but not this map line. Fix: bump to 0032.

### Notes
- Round 3's two majors are refuted by the code as it stands: `Checked.cr_number` defaults to `None` (app/violation_rules.py:43) and both predicates return `False` on unset values, covered by `tests/test_violations_extend.py::test_an_empty_row_is_neither_unpaid_nor_repeated`.
- Locking order is consistent: `_one` locks the violation row then the company (`FOR UPDATE OF companies`); 0032's downgrade takes `violations, companies` in the same order, so no deadlock, and the ACCESS EXCLUSIVE lock closes the count-then-drop race round 1 raised. The lock only holds because `alembic/env.py` wraps `run_migrations()` in `context.begin_transaction()` — worth keeping in mind if that env changes.
- The two choices listed in `docs/DECISIONS.md` 2026-12-31 are implemented exactly as written and are still marked "for the owner to confirm": the CR is exempt from the national-ID shape check (a 10-digit CR starting with 1 or 2 is written to `companies.cr_number` and into `audit_log.after`), and one company row keeps only the first CR seen.
- `GET /violations?invoice_status=none` filters on the stored value `none`; rows whose `invoice_status` is NULL (older data, or a faulty item) are not returned by it. That matches the contract's enum but is worth a line in the feature doc for the web screen.
- Everything else on the checklist is clean: files within limits (longest touched code file `app/violation_rules.py` 201 lines, new test file 259), `openapi.json` plus the two generated web outputs regenerated in the same PR with no other `web/` change, additive only, new audit action `company.cr_number` documented in `docs/AUDIT.md` and tested, invented CR/ID values only, no item data in logs or verdicts.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...38d95dda6648 on 2026-12-31 22:45._

### Verdict
owner approval

### Reason
merge of main only (#178, #179); DECISIONS.md conflict, both rows kept; AI rounds used up

### Approved commits
- 38d95dd Merge remote-tracking branch 'origin/main' into feat/backend-violations-extend

### Findings
None.
