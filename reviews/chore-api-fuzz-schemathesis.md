# Review: chore/api-fuzz-schemathesis

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli)  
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

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...a63e64f8363d on 2026-12-23 12:08._

### Verdict
approve with nits

### Findings
1. **[minor]** tests/test_api_fuzz.py:175 — rule coderabbit: **Quoted server file paths in JSON responses pass the leak check.** `no_leak` scans the serialized JSON text. A JSON string stores each `"` as `\"`, so the `File \"[^\"]+\.py\"` alternative in `LEAK` (tests/test_api_fuzz.py:61) does not match `File "/srv/service.py", line 10`. The path alternatives cover only `/home`, `/usr`, `/app` and `/opt`. `no_leak` then accepts the response. The direct checks at tests/test_api_fuzz.py:268 and tests/test_api_fuzz.py:295 have the same gap. They scan the raw `r.text` JSON body without `server_text`. Keep the serialized scan and also scan the decoded string values. Decoded values alone miss a `SELECT` that an escaped newline separates from `FROM`. The serialized scan keeps the doubled-backslash Windows alternative working, so the regex does not change. Keep the `input` filtering before both scans. <details> <summary>Suggested fix</summary> Add a regression case beside the existing leak-check assertions: </details>

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
