# Balady Watch — مراقب التراخيص الذكي (MVP)

```powershell
py -3.11 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:ANTHROPIC_API_KEY = "sk-ant-..."   # see .env.example
python cli.py seed                        # بيانات تجريبية
python cli.py status                      # جدول التراخيص
python cli.py check                       # تشغيل التنبيهات + طابور التجديد
python cli.py add-license cert.pdf --branch RYD-001   # استخراج بالـ AI
```

Structure:
- `app/models.py` — schema (companies, branches, licenses, alerts, renewal_jobs)
- `app/extractor.py` — Claude Vision extraction (Hijri → Gregorian)
- `app/rules.py` — 90/60/30/7-day rules + civil-defense dependency check
- `cli.py` — Typer CLI

Next: WhatsApp alerts, UiPath Orchestrator queue push for `renewal_jobs`, FastAPI + dashboard.
