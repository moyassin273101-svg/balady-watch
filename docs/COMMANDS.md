# Commands

Every command of the project (moved from `CLAUDE.md`, which keeps the daily ones). Windows
PowerShell, Python 3.11 installed with `uv`, Docker Desktop for the local infrastructure.
Stop the infrastructure you started when you are done: `powershell -File scripts/infra.ps1 down`.

## Backend

```powershell
uv venv --python 3.11 --seed .venv; .\.venv\Scripts\Activate.ps1   # Python comes from uv, not `py`
pip install -e ".[dev]"              # only with (.venv) showing in the prompt
Copy-Item .env.example .env          # then set GEMINI_API_KEY (or another provider)
powershell -File scripts/setup-dev.ps1   # once per clone: enables the pre-push hook

powershell -File scripts/infra.ps1 up      # local infra (fills missing secrets in .env)
powershell -File scripts/infra.ps1 smoke   # functional checks of every service
powershell -File scripts/infra.ps1 mcp-role   # read-only DB role for the Postgres MCP server (docs/MCP.md)
powershell -File scripts/infra.ps1 backup  # encrypted backup outside the repo (docs/RECOVERY.md)
powershell -File scripts/restore.ps1       # prove the newest backup restores (throwaway DBs)
k6 run --no-usage-report tests/load/smoke.js  # local load smoke test (API on 127.0.0.1:8000)
powershell -File scripts/security.ps1      # semgrep, bandit, pip-audit, pnpm audit, trivy, checkov (Docker)

alembic upgrade head                 # schema (also run by init/seed/import and API startup)
alembic revision -m "add x"          # new migration: write upgrade AND downgrade by hand
python cli.py seed --reset           # demo data (20 branches)
python cli.py import samples/licenses_sample.xlsx
python cli.py status
python cli.py check
python cli.py intake-cleanup         # daily: unconfirmed uploads and previews past INTAKE_CLEANUP_DAYS
python cli.py add-license cert.pdf --branch RYD-001
python cli.py create-admin admin@deraah.test   # first admin (roles live in the platform DB)
python cli.py set-robot-operator you@deraah.test   # robot_operator role + balady_main operator/Nafath owner
python cli.py set-console-operator robot.pc1@deraah.test   # robot_console role for the robot PC's device user
python cli.py console-test-run --process Balady_License   # dev only, local DB: one ready run for the console (docs/features/robot-console-test.md)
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
python scripts/typecheck.py          # mypy on app/ and api/: fails on errors not in the baseline
pytest tests/test_rules.py -q        # one file
```

## Web (`web/`, pnpm)

The package manager is pnpm at the exact version in `web/package.json` `"packageManager"`,
run through corepack. There is no `package-lock.json`; never run `npm install` there.
Details and the dependency settings: `web/README.md`; skill `web-commands`.

```powershell
corepack enable                      # once per machine
pnpm install --frozen-lockfile       # in web/
pnpm run dev                         # http://localhost:3000
pnpm run lint
pnpm run typecheck
pnpm run build                       # needs NEXT_PUBLIC_API_URL and NEXT_PUBLIC_S3_URL (web/README.md)
pnpm test
pnpm audit                           # CI blocks on high and critical
pnpm run gen:api                     # regenerate src/types/api.d.ts from ../openapi.json
pnpm run --if-present gen:zod        # regenerate src/schemas/generated/*.gen.ts (once it exists)
# auditing a candidate dependency before recommending it: docs/DEPENDENCIES.md "Comparing candidates"
```

### Demo-path smoke test (local only)

One command, in `web/`, while the local dev stack runs (skill `demo-setup`: infra, the seeded
demo data, the API and the built web app on http://localhost:3000):

```powershell
pnpm run smoke
```

It signs in as `admin@deraah.test` (Keycloak), checks the dashboard's KPI cards, opens a
license with an open case, the case and its timeline, then the calendar on this month and on a
past month (the `GET /assets` range it asks for). File: `web/e2e/demo-path.spec.ts`; settings:
`web/playwright.config.ts`.

- **Password:** the existing `KC_DEMO_PASSWORD`, from the process env or else the repository's
  `.env`. Never hardcoded and never printed: it is set in the form through `evaluate`, not
  `fill` (a failed fill writes its value into the error), and traces, screenshots and videos
  are off, so it is not written to `web/test-results/` either.
- **Once per machine:** `pnpm exec playwright install chromium` (the browser goes to the user's
  cache, not the repository).
- **Web app:** `http://localhost:3000` only, the one origin the local Keycloak client
  `balady-web` redirects back to. **Option:** `SMOKE_USER` (another demo user).
- Not in `pnpm test` (vitest reads `src/` only) and not in CI: CI has no Keycloak or demo data.
