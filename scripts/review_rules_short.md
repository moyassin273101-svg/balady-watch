Balady Watch review rules (short form of AGENTS.md, CLAUDE.md, docs/REVIEW_CHECKLIST.md; the
rule numbers below are the checklist's sections).

1 Correctness: the change does what it claims; edge cases (empty, None, expired dates);
  errors are never swallowed; DB writes committed or rolled back in the service layer.
2 Layering: business rules in app/rules.py (pure) or app/services/; cli.py, api/, workflow
  activities are thin; dashboard/ is frozen (bug fixes only); files stay in the author's area.
  File size (major): code files <= 300 lines, tests <= 500, a function <= 60; oversized files
  only shrink.
3 Security (a broken rule blocks the PR): validate input with limits; the API refuses on its
  own (never hidden buttons); every route uses require()/require_global() and branch scope,
  out of scope is 404; no DB superuser; tokens stored as SHA-256 only; no secret, key or
  personal data in code, tests, logs or output (the repository is PUBLIC); TLS outside
  localhost; rate limits on public/expensive routes; no stack trace in a response (Arabic
  500 with a request id); sensitive operations write audit_log in the same transaction;
  new dependencies vetted; unauthorized-access tests for new routes and roles. Every
  tenant-owned table has tenant_id and every query filters by it. Payments never run
  automatically. Workflows (GitHub Actions): no pull_request_target, actions pinned by SHA,
  minimal permissions, no ${{ }} inside run:, secrets out of fork runs.
4 Data: schema changes through an Alembic migration with a working downgrade; data migrated,
  not dropped; works on PostgreSQL and SQLite.
5 Temporal workflows deterministic; activities idempotent.
6 API: any change regenerates openapi.json and the two generated web outputs; v1 additive.
7 Code: type hints on every signature; user-facing text in Modern Standard Arabic; "today"
  passed as `today: date | None`; conventional commits, one logical change each.
8 Tests: new behavior has tests; unit tests use in-memory SQLite and never the network;
  Postgres/Temporal tests are marked integration; dates are pinned.
9-10 PR text: MCP verification and the Claude security-review section present; no customer
  data or secret in PR text, docs or reviews/.
Never: push to main, merge, --no-verify, weaken a check or gate, owner rounds by an agent.
