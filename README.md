# Balady Watch — مراقب التراخيص الذكي (MVP)

```powershell
python -m venv .venv   # Python 3.11+; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:ANTHROPIC_API_KEY = "sk-ant-..."   # see .env.example
python cli.py seed                        # بيانات تجريبية (20 فرع) — أضف --reset لمسح القديم
python cli.py import samples/licenses_sample.xlsx   # استيراد من Excel
python cli.py status                      # جدول التراخيص
python cli.py check                       # تشغيل التنبيهات + طابور التجديد
python cli.py add-license cert.pdf --branch RYD-001   # استخراج بالـ AI
```

### Dashboard (Streamlit)
```powershell
python cli.py seed --reset                  # بيانات العرض
streamlit run dashboard/streamlit_app.py    # http://localhost:8501
```
الصفحات: الرئيسية (مؤشرات + "محتاج تتصرف النهارده")، جدول التراخيص بالفلاتر، رفع شهادة (يحتاج `ANTHROPIC_API_KEY`)، التنبيهات + زرار "تشغيل الفحص".

### استيراد Excel
أول شيت، وصف العناوين لازم يكون:
`كود الفرع | اسم الفرع | المدينة | نوع الترخيص | رقم الترخيص | تاريخ الانتهاء`
- النوع: بلدي / دفاع مدني / سجل تجاري / لوحة / أخرى (أو الاسم الإنجليزي)
- التاريخ: خلية تاريخ أو `YYYY-MM-DD` أو `DD/MM/YYYY`
- الفرع الموجود يتعرف بالكود، والترخيص الموجود (فرع + نوع + رقم) يتحدّث تاريخه بدل ما يتكرر
- الصفوف الغلط تتخطّى ويتطبع رقمها والسبب
- ملف نموذج: `samples/licenses_sample.xlsx`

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
- `app/services/` — DB use cases shared by CLI, API and dashboard (`checks`, `licenses`, `dashboard`, `importer`, `seed`)
- `dashboard/` — Streamlit dashboard (Arabic RTL)
- `api/` — FastAPI app
- `tests/` — pytest
- `web/` — production web frontend (later)
- `cli.py` — Typer CLI

Next: tenant scoping + auth on the API, WhatsApp alerts, UiPath Orchestrator queue push for `renewal_jobs`, dashboard in `web/`.
