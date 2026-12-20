# CLAUDE.md — Balady Watch

@AGENTS.md

`AGENTS.md` (imported above) holds the team rules and the non-negotiables; it overrides
anything here that conflicts. Both files stay at or under 120 lines
(`tests/test_instruction_files.py`): a procedure goes into a skill, reference text into
`docs/`, never back in here.

## What this is
Balady Watch is a SaaS licensing-operations platform for Saudi retail chains: Balady
(municipal), Civil Defense, Commercial Register and signboard licenses, plus operational
contracts. Every asset at ≤ 90 days opens a renewal **Case** that runs a workflow template on
Temporal; steps are `robot` (UiPath, attended), `human` (email task + "تم"), `approval` and
`agent_check` (rules + LLM). Keycloak is identity only; roles, scopes and assignment live in
the platform DB (Casbin). Design: **`docs/DESIGN.md` (v2)**, read it first. Where the code
stands and the full map: `docs/LAYOUT.md`.

## Layout (brief; every module: `docs/LAYOUT.md`)
```
app/          models/, services/ (DB use cases), rules.py (pure, no DB writes), portals/
              (one adapter per government portal), authz.py (Casbin POLICY), extractor.py
api/          FastAPI: thin routes under /api/v1, deps.py (guards), schemas*.py, ratelimit.py
workflows/    the case engine on Temporal (activities over app.services); worker.py
agents/       renewal agent (Pydantic AI): exactly five tools, no pay / accept / delete
orchestrator/ robot contract in code + the mock robot
alembic/      migrations (0001 → 0023); scripts/  review, gates, security, infra, hooks
tests/        pytest (unit: in-memory SQLite, no network; `integration` marker for CI)
web/          Next.js + Refine (pnpm): the frontend session's; backend: generated API outputs only
dashboard/    Streamlit, FROZEN (bug fixes only)
docs/         DESIGN.md, features/ (one handoff file per feature), SECURITY.md, ...
openapi.json  generated API contract consumed by web/; cli.py: Typer CLI
```
Business logic lives in `app/rules.py` and `app/services/`. `cli.py`, `api/`, `dashboard/`
and Temporal activities are thin layers over services: never duplicate logic there.

## Commands (Windows PowerShell, Python 3.11; all of them: `docs/COMMANDS.md`)
```powershell
uv venv --python 3.11 --seed .venv; .\.venv\Scripts\Activate.ps1   # Python comes from uv
pip install -e ".[dev]"                    # only with (.venv) in the prompt
powershell -File scripts/setup-dev.ps1     # once per clone: git hooks
pytest                                     # unit tests; one file: pytest tests/test_rules.py -q
pytest -m integration                      # needs Postgres/Temporal (CI, or infra up)
python cli.py export-openapi               # after any API change
alembic revision -m "add x"                # new migration: upgrade AND downgrade by hand
uvicorn api.main:app --reload              # API at http://127.0.0.1:8000/docs
python cli.py worker                       # case engine; needs infra up
powershell -File scripts/infra.ps1 up      # local infra; `down` when you are done
powershell -File scripts/security.ps1 -Only semgrep -Baseline origin/main
powershell -File scripts/review.ps1 -Reviewer opencode   # independent round (non-Claude)
gh pr create                               # body: .github/pull_request_template.md
cd web; pnpm install --frozen-lockfile; pnpm run lint; pnpm run build; pnpm test   # never npm
```

## Code rules (digest; the full list: `docs/CODE_RULES.md`)
- Type hints on every function signature. Code, comments and commits in English.
- User-facing text (API `detail`, emails, alerts, agent summaries, end-user CLI output) is
  **Modern Standard Arabic**, never colloquial (`tests/test_arabic_copy.py`).
- Every tenant-owned table uses `TenantScoped`; set `tenant_id` on every insert and filter
  by it in every query.
- Every endpoint depends on `require(resource, action)` / `require_global(...)` (or
  `get_principal`) and narrows with `principal.branch_scope(...)`; never trust token roles.
- A sensitive operation calls `audit.record()` in the same transaction; a change the live
  panel shows calls `events.emit()` with ids only.
- Schema changes go through an Alembic migration with a working `downgrade`.
- Functions that depend on "today" take `today: date | None`. Tests never call the network
  and never use `balady_watch.db`.
- Local Postgres URLs use `127.0.0.1`, never `localhost`.
- File size: 300 lines (tests 500), a function 60; oversized files only shrink.

## Before a PR
`pytest` → skill `pr-security-review` (code changes) → skill `feature-handoff` (feature PRs)
→ skill `mcp-workflow` → skill `review-round` → commit `reviews/<branch>.md` → push →
`gh pr create` → watch CI and fix a red check yourself → stop and send the link. Never merge.

## Skills (`.claude/skills/<name>/SKILL.md`, loaded when the task matches)
| Skill | Use it when |
|---|---|
| `review-round` | running the independent review (chain, reviewer down, 3 rounds, `-ExtraRound`) |
| `owner-approval` | AI rounds are used up or no reviewer is available |
| `pr-security-review` | before every PR that changes code: Claude's `/security-review`, extra layer |
| `feature-handoff` | a feature PR: `docs/features/<feature>.md` from the template |
| `mcp-workflow` | the mandatory MCP steps and the PR's "MCP verification" evidence |
| `security-checks` | running `security.ps1`, a red Security job, a false positive |
| `ci-and-ruleset` | touching a workflow, a CI job, a path filter, the 7 required checks |
| `api-change` | adding or changing an endpoint or schema (`/api/v1`, `openapi.json`) |
| `new-migration` | any schema change |
| `audit` | a new or changed sensitive operation or changing route |
| `logging-request-id` | adding log lines, a middleware, an activity, an error path |
| `adding-a-portal` | a new government portal (Portal Adapter) |
| `demo-setup` | preparing or resetting the local demo |
| `web-commands` | working in `web/` with pnpm |

## Docs (`docs/`)
| File | What |
|---|---|
| `DESIGN.md`, `DECISIONS.md` | approved design v2; decisions log and the locked decisions |
| `LAYOUT.md`, `COMMANDS.md`, `CODE_RULES.md` | the full map, every command, every code rule |
| `REVIEW_GATE.md`, `REVIEW_CHECKLIST.md` | branch, PR and review rules; what reviewers check |
| `SECURITY.md`, `DEPENDENCIES.md`, `AUDIT.md` | the 12 rules, tools, public repo; vetting; audit coverage |
| `API_CONTRACT_P2.md`, `rpa/BALADY_ROBOT_CONTRACT.md` | API and robot contracts |
| `features/` | one handoff file per feature (`README.md` is the index) |
| `MCP.md`, `ADDING_A_PORTAL.md`, `DEMO_SCRIPT.md` | MCP servers; a new portal; the demo |
| `HANDOFF.md`, `API_HARDENING_REPORT.md` | project handoff notes; the hardening report |
| `RECOVERY.md` | backup, restore check, owner steps, production plan |
