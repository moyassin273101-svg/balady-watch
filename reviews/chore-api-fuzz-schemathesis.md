# Review: chore/api-fuzz-schemathesis

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...ad40b0a4ddf9 on 2026-12-23 11:58._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/SECURITY.md:344 — rule coderabbit: **Keep this oversized file from growing.** This file already exceeded 300 lines before this change. The new section increases its size. Move the guide into a separate document and shorten this file so its total line count decreases. As per coding guidelines, “File size: 300 lines (tests 500), a function 60; oversized files only shrink.”
2. **[minor]** tests/test_api_fuzz.py:95 — rule coderabbit: **Make the demo seed date injectable.** Both calls omit `today`. The supplied `seed_demo` implementation therefore uses `riyadh_today()`. The fixed Hypothesis seed does not fix this date-dependent database state. Add `today: date | None` to `_seed`, pass it to both calls, and have `world` supply a fixed date. As per coding guidelines, “Functions that depend on ‘today’ take `today: date | None`.”
3. **[minor]** tests/test_api_fuzz.py:168 — rule coderabbit: **Exclude reflected request input from the leak check.** If a validation error echoes `sqlalchemy.` in `detail[*].input`, `no_leak` fails even though the text came from the request. The same false failure can occur for the request values interpolated into errors in `api/cases.py:44` and `api/routes_core.py:114`. Exclude those reflected values from the scan, but keep scanning server-generated text. Check that reflected `sqlalchemy.` passes and the same text in a server-generated diagnostic still fails.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
