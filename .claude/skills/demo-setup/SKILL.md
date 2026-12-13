---
name: demo-setup
description: Prepare or reset the local management demo (infra up, demo-users, demo-seed, API, worker, web build, demo-run) and stop the infrastructure afterwards; follows docs/DEMO_SCRIPT.md.
---

# Demo setup (local only)

The presenter's script and the fallback plan: `docs/DEMO_SCRIPT.md` (Arabic). The demo
commands refuse `APP_ENV=production` and any Keycloak that is not local.

## Order (each step can be repeated safely)
```powershell
.\.venv\Scripts\Activate.ps1
powershell -File scripts/infra.ps1 up -Observability   # Postgres, Keycloak, Temporal, S3, Mailpit, Langfuse
powershell -File scripts/infra.ps1 smoke               # every service green
python cli.py demo-users --yes      # the realm's @deraah.test users; password from KC_DEMO_PASSWORD, never printed
python cli.py demo-seed --yes       # stop the worker first: it REBUILDS the local database
```
Then three terminals:
```powershell
uvicorn api.main:app                 # 1: the API
python cli.py worker                 # 2: case engine (Temporal) + task emails
cd ..\balady-watch-web\web; pnpm run build; pnpm run start   # 3: the web app on http://localhost:3000
```
Optional fourth: `python cli.py demo-run` plays the demo's people beside the worker.

## What must be true
- `.env`: `APP_ENV=development`, `DATABASE_URL` on `127.0.0.1` (never `sqlite://`, never
  `localhost`), `RPA_PROVIDER_DEFAULT=mock`, `RPA_MOCK_SCENARIO=ok`, `RPA_MOCK_STEP_SECONDS=2`,
  `AGENT_MODEL` empty (Gemini) or `scripted` (no LLM call).
- `web/.env.local` **before** `pnpm run build`: `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`,
  `NEXT_PUBLIC_S3_URL=http://localhost:8333` (the values are fixed at build time).
- Run `demo-seed` **before** the worker. If the worker was running, restart it: it reads case
  events from its position in the old database.
- Check: every demo user signs in; the accountant's tasks show BRD-006; robot screenshots
  show on the closed JBL-003; the live case RYD-003 moves.

## Rules
- `demo-seed` and `seed --reset` rebuild the **local** database. Never point them at anything
  else, and never run `infra.ps1 reset` without the owner.
- Demo data is invented (`@deraah.test`): never load customer data into it; the repository
  and its screenshots are public.
- Never print or paste `KC_DEMO_PASSWORD` or the contents of `.playwright-mcp/secrets.env`.
- **When you are done, stop what you started:** `powershell -File scripts/infra.ps1 down`,
  and stop the API, worker and web processes you launched (only those).
