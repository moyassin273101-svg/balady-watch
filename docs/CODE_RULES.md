# Code rules

The rules every change follows (moved from `CLAUDE.md` "Code rules" and `AGENTS.md` "File
size"; both keep a digest). Reviewers check them: `docs/REVIEW_CHECKLIST.md` §2 and §7.

## Layering

Business logic lives in `app/rules.py` (pure) and `app/services/` (DB use cases).
`cli.py`, `api/`, `dashboard/` and Temporal activities (`workflows/`) are thin layers over services — do not
duplicate logic there.

## Rules

- Type hints on every function signature (params and return).
- **File size (AGENTS.md "File size"):** code files (`.py`, `.ts`, `.tsx`) ≤ 300 lines, test
  files ≤ 500, a function or component ≤ 60 lines. Exempt: `openapi.json`,
  `web/src/types/api.d.ts`, `alembic/versions/`, `web/src/schemas/generated/*.gen.ts` (generated Zod schemas: that folder only, no
  sub-folders, not test files; the hook goes by the name, so a hand-written file under such
  a name is a review violation). Files already over the limit
  (`app/services/robots.py`, `api/schemas.py`, `app/extractor.py`, `scripts/review_gate.py`,
  `app/services/users.py`) must not grow: move the part you change to a new file. The
  pre-commit hook `file-size` refuses new or growing oversized files.
- User-facing messages (alerts, API error `detail`, CLI output meant for end users, emails)
  are in **Arabic**.
- **User text is in Modern Standard Arabic (فصحى), never colloquial** — the users are Saudi:
  API `detail`, emails (subject, body, buttons), `agent_steps` summaries, escalation and
  hand-off reasons, end-user CLI output. "هذه المهمة غير مسندة إليك", not "المهمة دي مش
  متعيّنة ليك"; "الرابط غير صالح", not "اللينك ده مش صحيح". `tests/test_arabic_copy.py`
  fails on common colloquial words (ده، دي، مش، عشان، اتـ، بتاع، لسه، إزاي، هيـ ...) in
  any Arabic string literal under `app/`, `api/`, `workflows/`, `agents/`, `orchestrator/`
  and `cli.py`.
- Code, identifiers, comments, docstrings, and commit messages are in **English**.
- Keep `app/rules.py` free of DB writes; persistence belongs in `app/services/`.
- Functions that depend on "today" take an optional `today: date | None` so tests can pin dates.
- "Today" is `app.timeutil.riyadh_today()` and now is `app.timeutil.utc_now()` (naive UTC, the
  stored form), in code and tests; ruff refuses `date.today()`, `datetime.utcnow()` and
  `datetime.now()` without tz (`DTZ011`, `DTZ003`, `DTZ005`), and `tests/test_time_sources.py`
  also refuses a bare reference such as a column's `default=datetime.utcnow`.
- Every tenant-owned table uses `TenantScoped`; set `tenant_id` explicitly on every insert and
  filter by it in every query (services take `tenant_id: str | None` → `current_tenant()`).
- Schema changes go through an Alembic migration with a working `downgrade`; keep
  `tests/test_migrations.py` green (models must equal `upgrade head` on SQLite and Postgres).
- Local Postgres URLs use `127.0.0.1`, never `localhost` (IPv6-first stalls on Windows).
- Tokens (email links, robot callbacks) are stored as SHA-256 hashes only.
- Every API endpoint depends on `require(resource, action)` / `require_global(...)` (or
  `get_principal`) and narrows queries with `principal.branch_scope(...)`; never trust roles
  from the Keycloak token. New resources/actions go into `app/authz.py` POLICY with tests.
- Role/permission/assignment changes go through `app/services/users.py` (writes audit_log);
  never UPDATE/DELETE `audit_log`.
- A sensitive operation calls `audit.record()` in the same transaction (who, what, outcome;
  never a token or a file's content). A new POST/PUT/PATCH/DELETE route is listed in
  `tests/test_audit_api.py` `CHANGING_ROUTES` with its action, and in `docs/AUDIT.md`.
- Any API change regenerates `openapi.json` in the same PR (CI checks it) and, with it,
  `web/src/types/api.d.ts` (and `web/src/schemas/generated/*.gen.ts` once `web/` has
  `gen:zod`); the backend changes no other `web/` file.
- A change the live panel must show (task, case, robot run/step, agent step) calls
  `app.services.events.emit()` in the same transaction, with ids only in the payload.
- The agent's tools are exactly the five in `agents/renewal/tools.py`; it never gets a tool
  that pays, accepts terms, approves or deletes (`tests/test_agent_tools.py`), and it changes
  the DB only through `app/services/agent_checks.py`. Agent tests use `FunctionModel` /
  `TestModel` (`ALLOW_MODEL_REQUESTS` is off in `tests/conftest.py`).
- Tests never call the network: mock `app.extractor.extract` or the provider SDK/HTTP call
  (no real LLM calls); mock SMTP, Keycloak and S3 in unit tests.
- Unit tests use in-memory SQLite via fixtures in `tests/conftest.py`, never `balady_watch.db`.
  Tests that need Postgres or Temporal are marked `@pytest.mark.integration` and run in CI.
- Extractor failures raise `ExtractorError(message, kind=..., detail=...)`: Arabic message for users,
  `kind` from `ERROR_KINDS`, `detail` technical (keys redacted). Classify provider errors in
  `classify_error()`, never in callers. Dashboard shows `detail` in a "تفاصيل تقنية" expander.
- Secrets come from env only (`.env` is git-ignored; document new vars in `.env.example`).
- The repository is **public** (`docs/SECURITY.md` "Public repository"): never commit customer
  data, real license numbers or secrets, also not in `reviews/`, docs, fixtures or PR text.
  PR workflows use `pull_request`, never `pull_request_target`; no `${{ }}` inside `run:`.
- One logical change per commit, conventional prefixes: `feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`, `ci:`.

## File size

Small files keep reviews and agent edits reliable. Reviewers reject a violation.

- A code file (`.py`, `.ts`, `.tsx`): **at most 300 lines**. A test file: **at most 500**.
- A function or a React component: **at most 60 lines**.
- Exempt: `openapi.json`, `web/src/types/api.d.ts`, `alembic/versions/`,
  `web/src/schemas/generated/*.gen.ts` (generated Zod schemas: that folder only, no
  sub-folders, not test files; the hook goes by the name, so a hand-written file under such
  a name is a review violation).
- Files over the limit today **must not grow**: `app/services/robots.py`, `api/schemas.py`,
  `app/extractor.py`, `scripts/review_gate.py`, `app/services/users.py`,
  `web/.../case-detail.tsx`. To change one, move the part you change to a new file (the
  file only shrinks). Splitting them fully is separate work
  (`refactor/backend-split-robots` is the first).
- The pre-commit hook `file-size` (`scripts/hooks/file_size.py`) refuses a new file over its
  limit and any file over its limit that the commit makes longer. Function length is checked
  in review.
