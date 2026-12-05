# CLAUDE.md — Balady Watch

## What this is
Balady Watch is a SaaS that monitors branch licenses for Saudi retail chains:
Balady (municipal), Civil Defense, Commercial Register, and signboard licenses.
It:
- alerts before expiry at 90 / 60 / 30 / 7 days (and when already expired),
- checks dependencies (a Balady license needs a valid Civil Defense certificate
  that does not expire before it),
- queues renewal jobs (`renewal_jobs`) for a UiPath robot to process,
- extracts license data from certificate images/PDFs with a vision LLM
  (LLM_PROVIDER = gemini | anthropic | ollama, default gemini)
  (Hijri dates converted to Gregorian).

## Layout
```
app/
  models.py          SQLAlchemy schema: companies, branches, licenses, alerts, renewal_jobs
  rules.py           Pure rules: evaluate(), check_dependencies() — no DB writes
  extractor.py       vision-LLM extraction -> dict; providers selected by LLM_PROVIDER
  services/
    checks.py        run_checks(): rules over all licenses -> alerts + renewal jobs
    licenses.py      create_from_extraction(), uncertain_fields()
    dashboard.py     read-only queries for the dashboard (KPIs, action list, tables)
    importer.py      import_excel(): bulk branches + licenses from .xlsx
    seed.py          seed_demo(): 20 demo branches
api/
  main.py            FastAPI app (branches, licenses, upload, check, renewal-jobs)
dashboard/
  streamlit_app.py   Streamlit entrypoint (Arabic RTL), pages in dashboard/views/
samples/             licenses_sample.xlsx (import template)
tests/               pytest (in-memory SQLite, no network)
web/                 production web frontend (not started)
cli.py               Typer CLI (init, seed, import, status, check, add-license)
```
Business logic lives in `app/rules.py` (pure) and `app/services/` (DB use cases).
`cli.py`, `api/` and `dashboard/` are thin layers over services (the dashboard calls services directly, not the API) — do not duplicate logic there.

## Commands (Windows PowerShell, Python 3.11+)
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env          # then set GEMINI_API_KEY (or another provider)

python cli.py seed --reset           # demo data (20 branches)
python cli.py import samples/licenses_sample.xlsx
python cli.py status
python cli.py check
python cli.py add-license cert.pdf --branch RYD-001
python cli.py test-llm               # check the configured LLM provider

uvicorn api.main:app --reload        # API at http://127.0.0.1:8000/docs
streamlit run dashboard/streamlit_app.py   # dashboard at http://localhost:8501

pytest                               # run all tests
pytest tests/test_rules.py -q        # one file
```

## Code rules
- Type hints on every function signature (params and return).
- User-facing messages (alerts, API error `detail`, CLI output meant for end users) are in **Arabic**.
- Code, identifiers, comments, docstrings, and commit messages are in **English**.
- Keep `app/rules.py` free of DB writes; persistence belongs in `app/services/`.
- Functions that depend on "today" take an optional `today: date | None` so tests can pin dates.
- Tests never call the network: mock `app.extractor.extract` or the provider SDK/HTTP call (no real LLM calls).
- Extractor failures raise `ExtractorError(message, kind=..., detail=...)`: Arabic message for users,
  `kind` from `ERROR_KINDS`, `detail` technical (keys redacted). Classify provider errors in
  `classify_error()`, never in callers. Dashboard shows `detail` in a "تفاصيل تقنية" expander.
- Tests use in-memory SQLite via fixtures in `tests/conftest.py`, never `balady_watch.db`.
- Secrets come from env only (`.env` is git-ignored; document new vars in `.env.example`).
- One logical change per commit, conventional prefixes: `feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`.
