# Review: chore/backend-security-rules

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: gemini (gemini/gemini-3.8-flash); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...c974ad2eeb42 on 2026-12-10 17:13._

### Verdict
approve with nits

### Findings
1. **[minor]** tests/test_authz_scope.py:176-183 — rule 12 (mass assignment): `test_completing_a_task_ignores_who_did_it` asserts `completed_by` only `if r.status_code == 200`. If the call returns 403, 404 or 422, the test still passes and proves nothing about the body fields. Fix: assert the expected status explicitly (make the fixture task completable by `owner`), then assert `completed_by == owner.id`, `assignee_id` and `tenant_id`.
2. **[minor]** scripts/dependency_gate.py:73-82 — rule 11: `problems()` looks for each package name anywhere in the whole section, including the template's own HTML comment (`name, version, pip or npm, why it is needed`). A new package called `pip`, `npm`, `name` or `version`, or a short name that appears in prose, passes without being named. Only `pyproject.toml` and `web/package.json` are watched. Fix: strip `<!-- -->` comments, and match names only on the `Package(s):` line(s). Note in `docs/DEPENDENCIES.md` that other manifests are out of scope.
3. **[minor]** api/failsafe.py:44-50 — rule 9: `redact()` covers `Bearer …` tokens, URL credentials and the values of secret-named env vars of 6 or more characters. A bare JWT or API key in an exception message, from a source that is not an env var, still reaches the log unredacted. Fix: also redact JWT-shaped strings (`eyJ[\w-]+\.[\w-]+\.[\w-]+`) and add a test.
4. **[nit]** tests/test_internal_errors.py:55-58 — the test name says the 500 "carries CORS headers" but only checks the middleware order. Fix: rename it to what it checks, or assert `Access-Control-Allow-Origin` on a 500 response.
5. **[nit]** tests/test_authz_matrix.py:101-104 — `test_matrix_size`'s second assertion is true by construction (`len(SUBJECTS)+3 == len(ROLES)+4`). Fix: drop it.
6. **[nit]** CLAUDE.md "Layout" — the new `api/failsafe.py`, `scripts/dependency_gate.py`, `docs/DEPENDENCIES.md` and the `tests/authz_routes.py` helper are not listed.

### Notes
- Middleware order is correct (CORS, then `InternalErrorMiddleware`, then `BodyCapMiddleware`, from the outside in). The traceback is logged once without `exc_info`, and a response that already started is not answered twice.
- The workflow handles the PR body safely: it goes through `env`, and the base branch's copy of the gate script is used.
- `tests/test_internal_errors.py` adds a route to the global `app` and removes it afterwards. It does not reset `app.openapi_schema`; this is safe only because nothing generates the schema while the route exists.
- `tests/authz_routes._guard_of` reads the `resource` and `action` free-variable names from the `require` closures in `api/deps.py`. Renaming them there would break the matrix with a `KeyError`.
- I did not open any files or run any commands; this review is from the diff only.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...2dc4cf550d7e on 2026-12-11 19:14._

### Verdict
changes requested

### Findings
1. **[major]** .github/workflows/dependency-vetting.yml:22 — rule 1.1: `actions/checkout@v7` and `actions/setup-python@v7` (line 27) reference non-existent action major versions (`actions/checkout` is at `v4` and `actions/setup-python` is at `v5`). The workflow will fail on GitHub Actions during job startup with an action resolution error. Fix: update the step declarations to `actions/checkout@v4` and `actions/setup-python@v5`.
2. **[nit]** tests/test_authz_scope.py:190 — rule 1.1: irregular spacing before `("done", owner.id, owner.id, DEFAULT_TENANT_ID)`. Fix: normalize to a single space.

### Notes
- Strong coverage for the 12 security non-negotiables: the authorization matrix (37 routes × 13 callers), branch/tenant scope boundaries, and secrets-at-rest assertions are well-designed.
- `api/failsafe.py` cleanly sits inside CORS so the frontend receives readable 500 payloads while keeping stack traces and tokens safely redacted in server logs.
- `scripts/dependency_gate.py` correctly parses normalized package identifiers and ignores template comments.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...6f5371fa81cb on 2026-12-11 19:18._

### Verdict
approve

### Findings
None.

### Notes
- Comprehensive enforcement of rules 2, 3, 5, 6, 9, 11, and 12, complete with regression tests for route guards, the authorization matrix, scope filtering, and mass-assignment protection.
- `InternalErrorMiddleware` cleanly captures unhandled exceptions inside CORS so browser clients receive well-formed, redacted 500 responses with the tracking request ID.
- `scripts/dependency_gate.py` and its corresponding workflow provide robust supply-chain gating against direct dependencies without imposing noise on version bumps or transitive audits.
- All touched and added files stay well within the size limits (functions ≤ 60 lines, code files ≤ 300 lines, test files ≤ 500 lines).
