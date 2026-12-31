# Review: feat/backend-violations-extend

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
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
