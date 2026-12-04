# Balady Watch — مراقب التراخيص الذكي (MVP)

```powershell
python -m venv .venv   # Python 3.11+; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:ANTHROPIC_API_KEY = "sk-ant-..."   # see .env.example
python cli.py seed                        # بيانات تجريبية
python cli.py status                      # جدول التراخيص
python cli.py check                       # تشغيل التنبيهات + طابور التجديد
python cli.py add-license cert.pdf --branch RYD-001   # استخراج بالـ AI
```

### API
```powershell
uvicorn api.main:app --reload      # http://127.0.0.1:8000/docs
```
| Method | Path | الوصف |
|---|---|---|
| GET | `/branches` | الفروع |
| GET | `/licenses?status=active\|renewing\|expired` | التراخيص (مرتبة بتاريخ الانتهاء) |
| POST | `/licenses/upload` | form: `branch_code` + `file` (PDF/صورة) → استخراج بالـ AI وحفظ |
| POST | `/check` | تشغيل القواعد → تنبيهات + طابور تجديد |
| GET | `/renewal-jobs?status=` | طابور التجديد لروبوت UiPath |

### Tests
```powershell
pytest
```

Structure:
- `app/models.py` — schema (companies, branches, licenses, alerts, renewal_jobs)
- `app/extractor.py` — Claude Vision extraction (Hijri → Gregorian)
- `app/rules.py` — 90/60/30/7-day rules + civil-defense dependency check (pure)
- `app/services/` — DB use cases shared by CLI and API (`checks`, `licenses`)
- `api/` — FastAPI app
- `tests/` — pytest
- `web/` — dashboard (later)
- `cli.py` — Typer CLI

Next: tenant scoping + auth on the API, WhatsApp alerts, UiPath Orchestrator queue push for `renewal_jobs`, dashboard in `web/`.
