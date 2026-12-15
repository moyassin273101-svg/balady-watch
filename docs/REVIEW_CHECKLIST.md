# Review checklist

Used by the independent reviewers (`scripts/review.ps1`) and humans to review every PR diff.
Rules come from `AGENTS.md`, `CLAUDE.md`, `docs/CODE_RULES.md` and `docs/DESIGN.md` (v2).

For each finding give: severity (**blocker** / **major** / **minor** / **nit**),
`file:line`, the rule broken (section + item number below), what goes wrong, and a fix.
Do not report style preferences that are not on this list as blockers.

## 1. Correctness
1. The change does what the PR claims; edge cases (empty input, `None`, expired dates,
   day-boundary values like 90/60/30/7 and 0) are handled.
2. Errors are not swallowed silently; failures surface with a clear message.
3. DB writes are committed (or rolled back) in the service layer, not halfway.

## 2. Architecture and layering
1. Business rules live in `app/rules.py` (pure, no DB writes) or `app/services/`.
2. `cli.py`, `api/`, `dashboard/` and workflow activities are thin; no duplicated logic.
3. `dashboard/` (frozen) changes are bug fixes only.
4. Files changed are inside the author's ownership area (`AGENTS.md`).
5. File size (`AGENTS.md` "File size"; a violation is at least **major**): a code file
   (`.py`, `.ts`, `.tsx`) has at most 300 lines and a test file at most 500; a function or
   React component has at most 60 lines. Exempt: `openapi.json`, `web/src/types/api.d.ts`,
   `alembic/versions/`, `web/src/schemas/generated/*.gen.ts` (generated Zod schemas: that
   folder only, no sub-folders, not test files; the hook goes by the name, so a hand-written
   file under such a name is a violation). A file that was already over the limit before the PR
   (`app/services/robots.py`, `api/schemas.py`, `app/extractor.py`,
   `scripts/review_gate.py`, `app/services/users.py`, `case-detail.tsx`) must not be longer
   after it: the changed part moves to a new file.

## 3. Multi-tenancy and security
0. **Security non-negotiables (AGENTS.md):** a PR that breaks any of the 12 rules is a
   **blocker**, whatever else it fixes: input trusted, authorization only in the UI, a route
   without `require()`/`require_global()`/`get_principal` (outside the `PUBLIC` list in
   `tests/authz_routes.py`), a superuser DB connection, a plain-text password or token, a
   secret in git, plain HTTP outside localhost, a rate limit removed, a trace or SQL in a
   response, a sensitive operation without `audit_log`, an unvetted dependency
   (`docs/DEPENDENCIES.md`), or a new route/role without unauthorized-access tests.
1. Every tenant-owned table has `tenant_id`; every query on it filters by tenant.
2. No secrets, keys or passwords in code, tests, fixtures or logs; new env vars are
   documented in `.env.example`.
3. Tokens (email links, robot callbacks) are stored as SHA-256 hashes only, are one-time,
   expire, and are bound to a user/job. Plain tokens are never logged or persisted.
4. API endpoints check authentication and authorization (roles/scope from the platform DB,
   not Keycloak roles). Branch officers only see their branches.
5. Role, assignment and delegation changes write an `audit_log` entry; `audit_log` is
   never updated or deleted.
6. Payments are never executed automatically; the platform only prepares and verifies.
7. File uploads validate type and size; user input is never used in raw SQL or paths.

## 4. Data and migrations
1. Schema changes come with an Alembic migration that has a working `downgrade`.
2. Data is migrated, not dropped (e.g. legacy `renewal_jobs` is moved, never deleted).
3. Migrations work on PostgreSQL; models still work on SQLite for unit tests.

## 5. Workflows (Temporal)
1. Workflow code is deterministic: no `datetime.now()`, `random`, network, DB or file I/O
   inside workflow functions; use `workflow.now()`, timers and activities.
2. Activities are idempotent and safe to retry.
3. Changing a running workflow's logic is versioned (`workflow.patched`) or justified.
4. SLA reminders/escalations use timers; human waits use signals.

## 6. API contract
1. Any API change regenerates `openapi.json` (`python cli.py export-openapi`) in the same PR,
   and with it the generated web outputs: `web/src/types/api.d.ts`, and
   `web/src/schemas/generated/*.gen.ts` once `web/` has `gen:zod`. The backend changes no
   other `web/` file. CI checks `openapi.json` only; the web outputs are checked here until
   the stale-schema test lands. A breaking change is expand–contract in three PRs (skill
   `api-change`); a PR that turns the required check `Web (lint + build)` red is not
   merged. Step 3 (removing the old shape) is the one allowed removal: accept it only if
   the shape is deprecated in `openapi.json`, no caller is left in `web/` or the robots
   (robot contract version bumped if it is a robot shape), and one release has passed.
2. Response models are explicit (Pydantic); status codes are meaningful.
3. Breaking changes to existing endpoints are called out in the PR description.

## 7. Code rules (`docs/CODE_RULES.md`)
1. Type hints on every function signature (params and return).
2. User-facing messages (alerts, API `detail`, end-user CLI output, emails) are in Arabic;
   code, identifiers, comments, docstrings and commit messages are in English.
   **User text is in Modern Standard Arabic (نصوص المستخدم بالعربي الفصيح)**, never
   colloquial (ده، دي، مش، عشان، اتـ، بتاع، لسه، إزاي، هيـ): API `detail`, email subject/body/
   buttons, `agent_steps` summaries, escalation/hand-off reasons, CLI output for users.
   `tests/test_arabic_copy.py` catches common colloquial words; flag any it misses.
3. Functions that depend on "today" accept `today: date | None`.
4. Extractor failures raise `ExtractorError(message, kind=..., detail=...)`, classified in
   `classify_error()` only.
5. Conventional commit prefixes; one logical change per commit.

## 8. Tests
1. New behavior has tests; bug fixes have a regression test.
2. Unit tests use in-memory SQLite fixtures from `tests/conftest.py`, never `balady_watch.db`.
3. Unit tests never call the network (LLM, SMTP, Keycloak, S3 are mocked).
4. Tests needing Postgres or Temporal are marked `@pytest.mark.integration`.
5. Tests pin dates (`today=`), not the real clock.

## 9. MCP verification (skill `mcp-workflow`)
1. Flag (**major**) a PR whose "MCP verification" section is missing or empty. Also flag one
   that ticks a step as done without evidence: libraries named, tables checked, roles and
   screens used, p95/error rate numbers, CI state. "N/A" needs a reason.
2. A change to a list, search or dashboard endpoint (or a query on a large table) without
   k6 p95 numbers before and after, or with a p95 regression above 20% left unexplained.
3. A secret value, token, password or customer/license row in the PR, screenshots, k6 output
   or logs (**blocker**).

## 10. Feature handoff and Claude's security review
1. A feature PR (it adds a feature, or changes what one does, who may use it, its endpoints,
   data or screens) without an added or updated `docs/features/<feature>.md` linked in the
   PR (**major**). "N/A" needs a reason (refactor, tooling, docs).
2. A handoff file that contradicts the diff: roles that do not match `app/authz.py` POLICY,
   a missing or wrong `/api/v1` path, a missing error status, an audit action the code does
   not write, tests that do not exist (**major**).
3. A PR that changes code without the "Security review (Claude, extra layer)" section, or
   with a finding neither fixed nor justified (**major**). That section is the author's own
   model: it never counts as the independent review.
4. Customer data, a real license number, a token or exploitable detail of an unfixed
   weakness in a handoff file or the PR (**blocker**): the repository is public.
5. `CLAUDE.md` or `AGENTS.md` over 120 lines, or a procedure pasted into them instead of a
   skill or a doc (**major**; `tests/test_instruction_files.py`).
