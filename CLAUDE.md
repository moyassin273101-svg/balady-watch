# CLAUDE.md — Balady Watch

## What this is
Balady Watch is a SaaS licensing-operations platform for Saudi retail chains: Balady
(municipal), Civil Defense, Commercial Register and signboard licenses, plus operational
contracts (maintenance, cleaning). The approved design is **`docs/DESIGN.md` (v2)** — read it
first; ignore `docs/archive/`. Team rules, ownership and locked decisions are in
**`AGENTS.md`** — they override anything here that conflicts.

Target (v2): every asset at ≤ 90 days opens a renewal **Case** that runs a workflow template
on Temporal; steps are `robot` (UiPath/Playwright), `human` (email task + "done" button),
`approval`, and `agent_check` (rules + LLM + read robot). Keycloak = identity only; roles,
scopes and assignment live in the platform DB (Casbin).

Current code (MVP, being migrated phase by phase per DESIGN.md §11):
- alerts before expiry at 90 / 60 / 30 / 7 days (and when already expired),
- dependency checks (a Balady license needs a valid Civil Defense certificate that does not
  expire before it),
- a renewal queue for UiPath (**legacy**: table `legacy_renewal_jobs` since P1, replaced by Cases in P2),
- license extraction from certificate images/PDFs with a vision LLM
  (LLM_PROVIDER = gemini | anthropic | ollama, default gemini; Hijri → Gregorian;
  `fake` = offline fixed extraction, local/test only; production refuses to start without a key).

## Layout
```
app/
  db.py              engine, SessionLocal, Base (naming convention), init_db() = alembic upgrade
  tenancy.py         current_tenant(): tenant slug for queries/new rows (default "deraah")
  logging_setup.py   configure_logging(): LOG_FORMAT=json|text, request fields on every line
  log_context.py     the request's log fields (request_id, tenant, internal user id, run_id)
  redaction.py       redact(): secrets out of every log line and traceback
  runtime.py         is_production(), refuse_production() (APP_ENV): development-only
                     features refuse production; refuse_sqlite(): API + worker need Postgres
                     (SQLite only with APP_ENV=test)
  authz.py           Casbin: ROLES and the role -> (resource, action) POLICY (code, not DB)
  migrations.py      upgrade_to_head / reset_schema / adopt pre-Alembic MVP SQLite DBs
  models/            tenancy (tenants, TenantScoped), org (companies, regions, branches),
                     assets (assets + License alias, alerts), legacy (legacy_renewal_jobs),
                     auth (users, roles, user_roles with scope, append-only audit_log),
                     cases (workflow_templates, template_steps, cases, tasks),
                     robots (portal_accounts, robot_definitions, robot_runs/_steps, documents),
                     agent (agent_steps, case_events = the live stream's outbox),
                     notify (notifications = the task email outbox)
  portals/           Portal Adapters: one file per government portal in adapters/ (balady.py
                     first): asset kind, template, account, robots, extraction hints.
                     The core reads app.portals, never a portal name (docs/ADDING_A_PORTAL.md)
  templates.py       StepDef/TemplateDef shape (each template lives in its adapter)
  rules.py           Pure rules: evaluate(), check_dependencies() — no DB writes
  extractor.py       vision-LLM extraction -> dict; providers selected by LLM_PROVIDER
  extractor_fake.py  LLM_PROVIDER=fake: fixed offline extraction (development/local/test only)
  llm_startup.py     check_llm_config(): the API refuses to start on an unusable LLM setup
  llm_probe.py       check_provider() for `python cli.py test-llm`
  services/
    checks.py        run_checks(): rules over all licenses -> alerts + renewal jobs
    templates.py     ensure_templates(): code templates -> workflow_templates rows
    cases.py         list_cases(), get_case() (timeline); re-exports open_due_cases()
    engine.py        step_case(): the step engine (next task, assignment + SLA, rejected →
                     a person, close), idempotent; what the case workflow waits for
    case_feed.py     the relay's reads: case_events → changed cases, running cases
    robots.py        RPA Bridge: run button (robot operator), account lock + queue, heartbeat
                     (TAB_CLOSED), timeouts, step/file callbacks, mock runs
    robot_results.py the robot's result callback + contract version check
                     (ROBOT_CONTRACT_MISMATCH)
    robot_definitions.py  which robot serves a step, robot steps of the templates, versions
    robot_registry.py     admin-managed robot definitions (seed only missing, audited),
                     set_robot_operator() for the CLI
    robot_views.py   robot read models: run item, case runs, account queue, diagnostics,
                     case documents, a task's robot / can_run_robot
    storage.py       S3 (screenshots, documents); MemoryStorage in tests
    events.py        emit(): queue a case event (ids only) in the transaction of the change
    stream.py        read_events(): render the outbox for a reader (REST shapes, scope)
    agent_steps.py   record_agent_step(), list_agent_steps() (GET /cases/{id}/agent-steps)
    tasks.py         my_tasks() (GET /me/tasks), sla_ratio()
    agent_checks.py  everything the agent may change: check verdict on a task, robot run of
                     the step, hand-off to a person (no payment, no terms, no delete)
    assignment.py    default_assignee(): role holder for a branch, narrowest scope first
    handoff.py       hand_to_human(), close_handoff(): a person closes a hand-off (note
                     mandatory; agent_steps + audit_log as a human decision)
    robot_guards.py  check_status before a new submit_renewal; 3 failed runs escalate
    human_tasks.py   complete_task() ("تم"), decide() (approvals; reject → licensing manager)
    documents.py     upload(): people's evidence (PDF/JPEG/PNG/WEBP by content, 10 MB, S3)
    notify.py        who gets a task email (queued in the notifications outbox)
    sla.py           apply_sla(): 50% reminder, 100% + manager, 150% escalation (engine)
    nafath.py        the Nafath owner's task opened by the robot's login step
    mailer.py        send_pending(): the outbox over SMTP; link token made at send, SHA-256
    email_render.py  Jinja2 task email (Arabic RTL); task_links.py: one-time email links
    robot_mock.py    run_mock(): the mock robot server-side; robot_errors.py: RobotError
    assets.py        list_assets(), summary() (GET /assets, /dashboard/summary)
    licenses.py      create_from_extraction(), uncertain_fields()
    dashboard.py     read-only queries for the dashboard (KPIs, action list, tables)
    importer.py      import_excel(): bulk branches + licenses from .xlsx
    seed.py          seed_demo(): 20 demo branches; seed_base() without cases
    demo.py          demo_seed(): the management demo, cases staged by the real engine (P2.6)
    demo_driver.py   the demo's people and robot operator through their services; run_live()
    demo_keycloak.py ensure_demo_users(): the realm import's @deraah.test users in the local
                     Keycloak (Admin API, KC_DEMO_PASSWORD; refuses production/non-local)
    renewal.py       apply_new_expiry(): a closing case renews its asset (download robot)
    tenants.py       ensure_tenant()
    users.py         users + role grants (audited), create_admin(), sync_login() (first login)
    access.py        Principal: can()/branch_scope() from grants (Casbin + scope)
    audit.py         record(): audit_log rows (append-only; outcome + request id),
                     record_denied(), page() (docs/AUDIT.md)
    case_opening.py  open_case(), open_due_cases() (audited: case.open)
    robot_settings.py  rpa_settings(): RPA_* env, insecure_urls()
api/
  main.py            FastAPI app: lifespan, middleware, the routers mounted by versioning.py
  versioning.py      every router under /api/v1 + its old path as a hidden deprecated alias
                     (Deprecation/Link headers; /rpa callbacks unchanged)
  routes_core.py     me, regions, branches, licenses, upload, check, renewal-jobs
  ratelimit.py       rate limits (`limits`): per tenant+user after sign-in (get_principal),
                     per client address for anonymous calls; 429 + Retry-After
  admin.py           /admin/*: users, role grants, roles catalog, audit log (global admin only)
  admin_robots.py    /admin/robot-definitions, /admin/robot-steps (robots:manage)
  audit_denied.py    a signed-in user's 403 = an access.denied audit row (rule 10)
  cases.py           /assets, /dashboard/summary, /cases, /cases/{id}, /cases/{id}/agent-steps
  tasks.py           /me/tasks, /tasks/{id}/complete|decide, /task-links/resolve, /documents
  stream.py          /cases/{id}/events/stream (SSE: poll the outbox, pings, token lifetime)
  schemas*.py        response models: schemas.py (shared), schemas_robots.py, schemas_live.py,
                     schemas_registry.py, schemas_tasks.py
  deps.py            get_db, Keycloak TokenVerifier, get_principal, require()/require_global()
  openapi_export.py  render/export openapi.json (the API contract)
  request_context.py X-Request-ID (validated or new), log fields, one access line per request
  failsafe.py        rule 9: uncaught error = Arabic 500 + request id, redacted trace in the
                     log; docs off in production unless API_DOCS=on
dashboard/           Streamlit (Arabic RTL) — FROZEN: bug fixes only until web/ replaces it
docs/
  DESIGN.md          approved design v2 (the reference)
  REVIEW_CHECKLIST.md  rules the independent reviewers check every PR against
  AUDIT.md           audit_log: what a row says, the coverage table, refused attempts
  API_HARDENING_REPORT.md  section 4 closed: versioning, rate limits, logs, audit
  SECURITY.md        security checks: tools, reading results, marking false positives;
                     "Public repository": what is public, what a fork's PR can reach;
                     "The 12 rules" status table (AGENTS.md "Security non-negotiables")
  DEPENDENCIES.md    rule 11: vetting checklist for a new dependency (PR "New dependency")
  MCP.md             the agents' MCP servers (.mcp.json): permissions, what leaves the machine
reviews/             independent review rounds per branch (committed in each PR)
infra/               docker-compose.yml (Postgres, Keycloak, Temporal, SeaweedFS S3, Mailpit)
scripts/             review.ps1 (independent review chain), review_gate.py (pre-push gate),
                     review_gemini.py, dependabot_gate.py (Dependabot PRs: dependency lines
                     + green checks, no review file, only the bot's own PR from this
                     repository; npm_lock.py: its package-lock.json rules; pnpm_gate.py +
                     pnpm_lock.py: its pnpm-lock.yaml rules), ci_paths.py (CI: integration and
                     infra jobs only for the paths that need them),
                     hooks/eslint_web.py, hooks/file_size.py,
                     setup-dev.ps1 (git hooks), security.ps1 + security_report.py (the
                     Security workflow's checks locally; docs/SECURITY.md),
                     infra.ps1 (up/down/reset/status/logs/smoke/mcp-role), smoke_infra.py,
                     mcp_readonly_role.sql (bw_mcp_readonly for the Postgres MCP server),
                     dependency_gate.py (rule 11: a new direct dependency is vetted in the PR body)
samples/             licenses_sample.xlsx (import template)
tests/               pytest (unit: in-memory SQLite, no network; `integration` marker);
                     load/ = k6 scripts (local API only; results git-ignored);
                     authz_routes.py = route walk + PUBLIC list for test_route_guards.py and
                     test_authz_matrix.py / test_authz_scope.py (rules 3 and 12)
SECURITY.md         security policy (public repo): private vulnerability reporting, versions
.mcp.json           MCP servers for the agents: playwright, chrome-devtools (isolated, no
                     telemetry), github (read-only), postgres (read-only role), context7
                     (docs/MCP.md; semgrep stays a CLI)
web/                 Next.js + Refine frontend — owned by OpenCode, do not edit
openapi.json         generated API contract consumed by web/
cli.py               Typer CLI (init, seed, import, status, check, add-license, create-admin,
                     set-robot-operator, agent-check, worker, export-openapi); cli_demo.py:
                     demo-users, demo-seed, demo-run (docs/DEMO_SCRIPT.md)
```
alembic/             migrations (0001 baseline MVP → 0002 tenants → 0003 regions/assets → 0004 legacy
                     → 0005 users/roles/audit → 0006 user_roles unique → 0007 cases
                     → 0008 robot runs → 0009 agent steps + case events
                     → 0010 tasks.check_claimed_at → 0011 robot registry + run versions
                     → 0012 one open task per step of a case → 0013 notifications + sla_stage
                     → 0014 tenants.workflow_key: case workflow ids per database
                     → 0015 case_events.request_id: the API request id for Temporal
                     → 0016 audit_log.outcome + request_id)
orchestrator/        robot contract in code (contract.py, ROBOT_CONTRACT_VERSION) and the mock
                     robot (mock.py)
agents/renewal/      Agent Core (Pydantic AI): run_check() in runner.py, the five tools in
                     tools.py (the whole registry), agent.py (instructions, Verdict), llm.py
                     (model from LLM_PROVIDER), tracing.py (optional Langfuse), settings.py,
                     scripted.py (AGENT_MODEL=scripted: deterministic demo/test model)
workflows/           the case engine on Temporal (P2.4): CaseWorkflow (case.py), activities over
                     app.services.engine and run_check, relay.py (case_events → signals),
                     mail.py (task emails), worker.py (`python cli.py worker`), cleanup.py
                     (demo-seed stops the old database's workflows), context.py (the API
                     request id as a Temporal header: relay → workflow → activity logs)
API contract: `docs/API_CONTRACT_P2.md`;
robot contract: `docs/rpa/BALADY_ROBOT_CONTRACT.md`.
Business logic lives in `app/rules.py` (pure) and `app/services/` (DB use cases).
`cli.py`, `api/`, `dashboard/` and Temporal activities (`workflows/`) are thin layers over services — do not
duplicate logic there.

## Commands (Windows PowerShell, Python 3.11)
```powershell
uv venv --python 3.11 --seed .venv; .\.venv\Scripts\Activate.ps1   # Python comes from uv, not `py`
pip install -e ".[dev]"              # only with (.venv) showing in the prompt
Copy-Item .env.example .env          # then set GEMINI_API_KEY (or another provider)
powershell -File scripts/setup-dev.ps1   # once per clone: enables the pre-push hook

powershell -File scripts/infra.ps1 up      # local infra (fills missing secrets in .env)
powershell -File scripts/infra.ps1 smoke   # functional checks of every service
powershell -File scripts/infra.ps1 mcp-role   # read-only DB role for the Postgres MCP server (docs/MCP.md)
k6 run --no-usage-report tests/load/smoke.js  # local load smoke test (API on 127.0.0.1:8000)
powershell -File scripts/security.ps1      # semgrep, bandit, pip-audit, pnpm audit, trivy, checkov (Docker)

alembic upgrade head                 # schema (also run by init/seed/import and API startup)
alembic revision -m "add x"          # new migration: write upgrade AND downgrade by hand
python cli.py seed --reset           # demo data (20 branches)
python cli.py import samples/licenses_sample.xlsx
python cli.py status
python cli.py check
python cli.py add-license cert.pdf --branch RYD-001
python cli.py create-admin admin@deraah.test   # first admin (roles live in the platform DB)
python cli.py set-robot-operator you@deraah.test   # robot_operator role + balady_main operator/Nafath owner
python cli.py test-llm               # check the configured LLM provider
python cli.py agent-check 12         # run the Renewal Agent on task 12 (real LLM call)
python cli.py export-openapi         # regenerate openapi.json after any API change
python cli.py worker                 # case engine (Temporal workflows + relay); needs infra up
python cli.py demo-users --yes       # the demo's users in the local Keycloak (password from KC_DEMO_PASSWORD)
python cli.py demo-seed --yes        # rebuild the local DB with the management demo (docs/DEMO_SCRIPT.md)
python cli.py demo-run               # play the demo's people beside the worker
powershell -File scripts/infra.ps1 up -Observability   # + Langfuse on http://localhost:3001

uvicorn api.main:app --reload        # API at http://127.0.0.1:8000/docs
streamlit run dashboard/streamlit_app.py   # dashboard at http://localhost:8501

pytest                               # unit tests (integration excluded by default)
pytest -m integration                # needs Postgres/Temporal (CI, or after docker compose up)
pytest tests/test_rules.py -q        # one file
```

## Workflow (see AGENTS.md)
- Work on `feat/backend-<topic>` branches. Never push to `main`, **never `--no-verify`**,
  never merge a PR yourself.
- Hooks (`scripts/setup-dev.ps1`): pre-commit runs gitleaks + semgrep + bandit + ruff +
  eslint (web/) + the file size rule; pre-push
  refuses any code commit not covered by an independent round (or a signed owner approval:
  `.\scripts\review.ps1 -OwnerApprove -Reason ...`, run by the owner only, never by an agent)
  in `reviews/<branch>.md`, and any last round with a blocker/major finding.
- Before opening a PR: `pytest`, then `powershell -File scripts/review.ps1` (backend chain:
  opencode deepseek → another OpenCode Zen free model → Gemini → `claude -p`; never the
  author's model), fix, re-run — **at most 3 AI rounds** (the review + two fix rounds; a fix
  after the third needs the owner's approval round). Commit the review file,
  summarize it in the PR, and list what is left under "Remaining review findings".
- If a reviewer CLI asks for an interactive login, stop and tell the owner.
- PRs touching auth/permissions/tokens owe a Codex round after 2026-12-22 (AGENTS.md table).
- Open PRs with `gh pr create`; the body follows `.github/pull_request_template.md`.
- MCP use is part of done: follow AGENTS.md "MCP workflow (mandatory)" (Context7, Postgres,
  Playwright, Chrome DevTools, k6, semgrep, GitHub) and fill the PR's "MCP verification"
  section (`docs/MCP.md`).

## Code rules
- Type hints on every function signature (params and return).
- **File size (AGENTS.md "File size"):** code files (`.py`, `.ts`, `.tsx`) ≤ 300 lines, test
  files ≤ 500, a function or component ≤ 60 lines. Exempt: `openapi.json`,
  `web/src/types/api.d.ts`, `alembic/versions/`. Files already over the limit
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
- Any API change regenerates `openapi.json` in the same PR (CI checks it).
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
