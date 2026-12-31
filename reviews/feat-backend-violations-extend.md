# Review: feat/backend-violations-extend

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
