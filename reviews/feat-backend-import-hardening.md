# Review: feat/backend-import-hardening

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: gemini (gemini/gemini-3.5-flash); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...87910f88dc21 on 2026-12-16 17:25._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/REVIEW_BACKLOG.md:36 — rule 10.2 / AGENTS.md "Locked decisions and environment": the rewrite drops the owner's condition on the remaining #99 items. The line used to say «Fix after the demo and **before any real import with more than one user** (owner, 2026-12-15)»; the new text says only «The rest: after the demo (owner, 2026-12-15)», so the stricter timing for the five items still listed below (including `import_file.py:131` and `master_sheet.py:98`) is lost without an owner decision. Fix: keep the condition, e.g. «the rest: after the demo and before any real import with more than one user (owner, 2026-12-15)».

2. **[minor]** docs/features/branches.md:6 (and docs/features/README.md:26) — rule 10.2: the feature file's header still says `Last updated | 2026-12-15, feat/backend-branches` although this branch changes its rules, tests and security notes (the same staleness is a tracked item for #96 at docs/REVIEW_BACKLOG.md:12). Fix: bump the date/branch on line 6 and the date of the «Branches (create, edit, deactivate) and the master sheet import» row in `docs/features/README.md`.

3. **[nit]** docs/features/branches.md:91 — rule 10.2 (accuracy): «the branch rows of the file are locked» is wider than the code: only the branches of the rows that were `valid` at preview and already exist are locked (`master_import.py:244-247`, `codes = {p["code"] for p in batch.plan if p["valid"]}`); a row that creates a branch has no row to lock, and a code inserted meanwhile by another request is caught by `uq_branches_tenant_id_code` and answered 409 `import_changed`. Fix: «the branch rows of the valid rows are locked (`FOR UPDATE`); a new code taken meanwhile by another request is 409 `import_changed` too».

4. **[nit]** api/schemas_branches.py:69,81 — rule 7.1: `_name = field_validator("name")(lambda v: _named(v))` wraps a function that already has the right signature in a lambda and names the validator with a leading underscore (an unannotated class attribute that only works because Pydantic keeps the descriptor proxy instead of turning it into a private attribute). Fix: `_name = field_validator("name")(_named)` or a plain `@field_validator("name") @classmethod def _check_name(cls, v: str | None) -> str | None: return _named(v)`; the same for `BranchPatch`.

5. **[nit]** app/services/branches.py:111 — rule 1.3: `create` calls `session.rollback()` inside the service on a code conflict, which rolls back the caller's entire transaction (any pending writes made before the call), while the docstring still says «flushes, the caller commits». Today both callers roll back anyway (`api/branches.py:_fail`, `master_import.commit`), so nothing is lost, but the side effect is surprising. Fix: do the insert in a savepoint (`with session.begin_nested():` and roll back only that) or say in the docstring that a conflict rolls the caller's transaction back.

### Notes
- `_replaced_ids` (`master_import.py:94-99`) runs `supersede.plan` a second time for every superseding license, right after `_license_action` (line 75) already computed the same plan; returning the plan's asset ids from `_license_action` (or passing the `Plan` out) would drop two queries per superseded license on each preview and commit of a large sheet.
- `access.rescoped` re-reads only the branch membership of region grants. A grant deleted or a role changed while the request is in flight is still decided from the request-start snapshot; the docscoped claim is limited to branch moves, which is fine — worth remembering if a later finding asks for CWE-367 on `user_role` too.
- No `openapi.json` regeneration is needed: `branch_before` and `replaces` live only in the stored plan and are dropped by `MasterImportPreview`/`MasterImportRow`/`MasterImportLicense`; the generated web types are unchanged.
- `_essence` reads `p.get("branch_before")`, so a preview created before this deploy (no such key) will always answer 409 `import_changed`; the draft TTL makes that short-lived, no action needed.
- The stored preview plan now holds the current values of the caller's in-scope branches (`branch_before`) and asset ids (`replaces`); out-of-scope rows keep `{}` and `[]`, and nothing new is serialised to the API.

## Round 2

_Reviewer: gemini (gemini/gemini-3.5-flash) - origin/main...767cc8c05ae1 on 2026-12-16 18:01._

### Verdict
approve

### Findings
None.

### Notes
- Excellent security hardening against TOCTOU / authorization race conditions (CWE-863/367) by re-evaluating principal region grants (`access.rescoped`) after taking `FOR UPDATE` row locks.
- Thorough preview state snapshotting (`branch_before` and license `replaces`) ensuring stale import previews cleanly reject with `409 import_changed`.
- Clear test coverage in `tests/test_import_hardening.py` verifying concurrent branch updates, region grant scope shifts, duplicate code collisions, and whitespace validation.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...d43bf62a838b on 2026-12-17 10:40._

### Verdict
approve with nits

### Findings
1. **[minor]** tests/test_import_hardening.py:38 — rule 8.1: the new "per key for attributes" guard (`branch_import.originals`, `master_import._essence`) is only tested in the direction where an attribute *outside* the plan changes (`test_a_field_outside_the_plan_may_change`). Nothing proves that a wanted attribute key whose current value changed since the preview answers 409 `import_changed`; a regression in the `attributes` branch of `originals()` (e.g. comparing the whole dict instead of the wanted keys, or dropping the key) would pass all tests. Fix: add a test that previews a row with `cr_number`, changes that branch's `cr_number` in another session, and asserts 409 `import_changed` with nothing written.
2. **[nit]** docs/features/branches.md:6 — rule 10.2: the handoff says `Last updated | 2026-12-16, feat/backend-import-hardening` while the index row in `docs/features/README.md` was updated in this same diff to 2026-12-17 (the commit date). The two files of one handoff contradict each other. Fix: use the same date in both.
3. **[nit]** docs/features/branches.md:94 — the new "Commit (all or nothing)" bullet wraps unevenly; line 94 (`…manager's region since the request began is out of scope) and the plan is computed again. 409 import_changed, with`) is about 120 characters, past the ~100-character wrap the backlog tracks for docs (docs/REVIEW_BACKLOG.md #91). Fix: rewrap lines 91–98 at the same width as the other bullets.

### Notes
- The two new `docs/REVIEW_BACKLOG.md` entries (the `session.rollback()` in `branches.create` and the second `supersede.plan` in `_replaced_ids`) match the code exactly; both callers of `create` do roll back anyway, and the duplicate query is pure waste, not a correctness issue.
- Previews created before this change have no `branch_before` in their stored plan, so their commit now answers 409 `import_changed` (`p.get("branch_before")` is `None` vs `{}`). That is fail-closed and these previews expire with `DRAFT_TTL`; no migration needed, just be aware after a deploy.
- `branch_before` and `replaces` live in the stored plan but are not in `MasterImportRow`/`MasterImportLicense`, so FastAPI's `response_model` filters them: the preview response shape and `openapi.json` are unchanged (no regeneration needed).
- The last commit is the merge d43bf62 of `origin/main` after round 2 (33a1ada); confirm the review gate accepts the merge before pushing (the rule about commits touching code after a clean round).
