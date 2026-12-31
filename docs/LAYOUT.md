# Repository layout

The full map of the repository (moved from `CLAUDE.md`, which keeps the short version).
Keep it current: a PR that adds a module adds its line here.

## Where the product stands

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

## The tree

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
    console_harness.py    the robot console's local test harness: set_console_operator(),
                     create_test_run() (development, local database only)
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
    stage_proof.py   renewal v5: a staged step's proof read from stored data;
                     result_problems() (a robot result without proof)
    stage_gate.py    hold(): the engine never passes a stage without proof; archive()
                     (once per case); require(): a person's finish needs the proof
    proof_recheck.py recheck(): a step waiting for the robot's reading goes back to it
    stages.py        stage_views(), current_stage(): CaseDetail.stages / CaseItem.stage
    portal_submission.py  record(): stage 3 by hand (request number + screenshot)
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
    licenses.py      create_from_extraction(), uncertain_fields(), field_problems()
    intake.py        extract_draft(), confirm_draft(): the reviewed certificate upload
    supersede.py     supersede(): a new license archives the old one; the running case rule
    asset_status.py  set_status(): suspended / cancelled + alert; asset_documents.py: links
    dashboard.py     read-only queries for the dashboard (KPIs, action list, tables)
    importer.py      the import sheet's columns, cell helpers, write_template();
                     import_cli.py: import_excel() of the CLI, on the same plan as the API;
                     intake_cleanup.py: cleanup() of unconfirmed uploads and previews
    import_file.py   read_rows(): the uploaded .xlsx read safely; import_plan.py: preview(),
                     commit() of the API import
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
    case_opening.py  open_case(), open_due_cases(), open_for_status() (audited: case.open)
    case_triggers.py the admin's links: situation → template, robot (case_trigger.update)
    violation_cases.py a person opens a case about a violation; its buttons and alerts
    branches.py      create / edit / deactivate a branch, scoped (branch.create, branch.update)
    branch_import.py the branch part of a master sheet row
    master_sheet.py  the master sheet's columns and the reading of a row's licenses
    master_import.py master sheet import: preview → commit (master_sheet.import)
    bands.py         one band per license (the dashboard's rule, also GET /assets?band=)
    license_dashboard.py  dashboard counts by band, region, branch, kind (one query)
    action_list.py   the dashboard's ranked action list (one UNION, paged)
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
  admin_triggers.py  /admin/case-triggers (case_triggers:manage)
  branches.py        /branches (create, details, edit; branches:manage), /imports/master
  dashboard.py       /dashboard/licenses, /dashboard/actions (assets:read)
  audit_denied.py    a signed-in user's 403 = an access.denied audit row (rule 10)
  cases.py           /assets, /dashboard/summary, /cases, /cases/{id}, /cases/{id}/agent-steps
  tasks.py           /me/tasks, /tasks/{id}/complete|decide, /task-links/resolve, /documents
  imports.py         /imports/licenses (preview), /imports/{id}(/commit), the template
  intake.py          /licenses/extract, /licenses/drafts/{id}(/confirm), /assets/{id}/status|documents
  stream.py          /cases/{id}/events/stream (SSE: poll the outbox, pings, token lifetime)
  schemas*.py        response models: schemas.py (shared), schemas_robots.py, schemas_live.py,
                     schemas_registry.py, schemas_tasks.py, schemas_assets.py, schemas_intake.py,
                     schemas_imports.py, schemas_stages.py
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
  LAYOUT.md          this file; COMMANDS.md: every command; CODE_RULES.md: every code rule
  REVIEW_GATE.md     branches, PRs, the review gate, Dependabot PRs, Codex rounds owed
  features/          one handoff file per feature (README.md index, TEMPLATE.md)
  MCP.md             the agents' MCP servers (.mcp.json): permissions, what leaves the machine
reviews/             independent review rounds per branch (committed in each PR)
infra/               docker-compose.yml (Postgres, Keycloak, Temporal, SeaweedFS S3, Mailpit)
scripts/             review.ps1 (independent review chain), review_gate.py (pre-push gate),
                     review_gemini.py, dependabot_gate.py (Dependabot PRs: dependency lines
                     + green checks, no review file, only the bot's own PR from this
                     repository; pnpm_gate.py + pnpm_lock.py: its pnpm-lock.yaml rules; a
                     package-lock.json is refused by name), ci_paths.py (CI: integration and
                     infra jobs only for the paths that need them), typecheck.py +
                     mypy_baseline.json (mypy on app/ and api/, new errors only),
                     hooks/eslint_web.py, hooks/file_size.py,
                     setup-dev.ps1 (git hooks), security.ps1 + security_report.py (the
                     Security workflow's checks locally; docs/SECURITY.md),
                     infra.ps1 (up/down/reset/status/logs/smoke/mcp-role/backup), smoke_infra.py,
                     backup.ps1 + backup_run.py (backup: backup_core.py paths, retention,
                     manifest, log; backup_pg.py Postgres tools; backup_crypto.py age),
                     restore.ps1 + restore_run.py + restore_smoke.py (restore check into
                     throwaway databases; docs/RECOVERY.md),
                     mcp_readonly_role.sql (bw_mcp_readonly for the Postgres MCP server),
                     dependency_gate.py (rule 11: a new direct dependency is vetted in the PR body),
                     instruction_files.py (CLAUDE.md and AGENTS.md within 120 lines; skills
                     valid: pre-commit hook and CI's Backend job)
samples/             licenses_sample.xlsx (import template)
tests/               pytest (unit: in-memory SQLite, no network; `integration` marker);
                     load/ = k6 scripts (local API only; results git-ignored);
                     authz_routes.py = route walk + PUBLIC list for test_route_guards.py and
                     test_authz_matrix.py / test_authz_scope.py (rules 3 and 12)
SECURITY.md         security policy (public repo): private vulnerability reporting, versions
.claude/skills/     project skills, one folder per procedure (SKILL.md with name + description;
                     index in CLAUDE.md), loaded by Claude Code when the task matches
.mcp.json           MCP servers for the agents: playwright, chrome-devtools (isolated, no
                     telemetry), github (read-only), postgres (read-only role), context7
                     (docs/MCP.md; semgrep stays a CLI)
web/                 Next.js + Refine frontend (pnpm): owned by the frontend Claude Code
                     session; the backend edits only the generated API outputs
                     (src/types/api.d.ts, src/schemas/generated/*.gen.ts)
openapi.json         generated API contract consumed by web/
cli.py               Typer CLI (init, seed, import, status, check, add-license, create-admin,
                     set-robot-operator, agent-check, worker, export-openapi); cli_demo.py:
                     demo-users, demo-seed, demo-run (docs/DEMO_SCRIPT.md); cli_intake.py:
                     intake-cleanup (daily); cli_console.py: set-console-operator,
                     console-test-run (docs/features/robot-console-test.md)
```
alembic/             migrations (0001 baseline MVP → 0002 tenants → 0003 regions/assets → 0004 legacy
                     → 0005 users/roles/audit → 0006 user_roles unique → 0007 cases
                     → 0008 robot runs → 0009 agent steps + case events
                     → 0010 tasks.check_claimed_at → 0011 robot registry + run versions
                     → 0012 one open task per step of a case → 0013 notifications + sla_stage
                     → 0014 tenants.workflow_key: case workflow ids per database
                     → 0015 case_events.request_id: the API request id for Temporal
                     → 0016 audit_log.outcome + request_id
                     → 0017 license intake: asset versions, license_drafts, documents.asset_id
                     → 0018 license_imports: an Excel import waiting for its commit
                     → 0019 intake cleanup marks: file_deleted_at, purged_at
                     → 0020 case_triggers; cases.trigger and robot_definition_id
                     → 0021 branches.is_active, attributes; assets.notes; license_imports.kind
                     → 0022 assets.status_before_renewal, expiry_update_due_at (in_renewal)
                     → 0023 step outcomes: template_steps.outcomes, next_by_outcome;
                       tasks.outcome; cases.outcome
                     → 0024 robot_clients (batch robot tokens, SHA-256 only)
                     → 0025 masar_requests; tasks.batch_claim_*; branches.masar_branch_name;
                       robot actions masar_*, mode batch)
                     → 0026 tasks.batch_client_id (who holds a batch lease)
                     → 0027 case_settings (a tenant's renewal template version)
                     → 0028 violations, violation_runs, alerts by kind and topic
                     → 0029 job_runs, the daily_job alert kind (the scheduled daily job)
                     → 0030 robot_consoles, console reservations on robot_runs
                     → 0031 template_steps.stage / proof; cases.portal_request_no;
                       robot actions read_nafath_status, attach_documents (renewal v5)
                     → 0032 violations.invoice_no / establishment_name / license_type /
                       notes / raw_status; companies.cr_number
                     → 0033 cases.violation_id, triggers unpaid_fine / objection;
                       cr_number moves from companies to violations
orchestrator/        robot contract in code (contract.py, ROBOT_CONTRACT_VERSION) and the mock
                     robot (mock.py); mock_batch.py: the mock Masar batch robot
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
