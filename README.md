# Balady Watch — مراقب التراخيص الذكي (MVP)

```powershell
python -m venv .venv   # Python 3.11+; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env              # واملا مفتاح المزوّد (شوف تحت)
python cli.py seed                        # بيانات تجريبية (20 فرع) — أضف --reset لمسح القديم
python cli.py import samples/licenses_sample.xlsx   # استيراد من Excel
python cli.py status                      # جدول التراخيص
python cli.py check                       # تشغيل التنبيهات + طابور التجديد
python cli.py add-license cert.pdf --branch RYD-001   # استخراج بالـ AI
```

### البنية المحلية (Docker Compose)
```powershell
powershell -File scripts/infra.ps1 up       # بيكمّل الأسرار الناقصة في .env بقيم عشوائية ويشغّل كل حاجة لحد ما تبقى healthy
powershell -File scripts/infra.ps1 status   # الحالة
powershell -File scripts/infra.ps1 down     # إيقاف (البيانات بتفضل)
powershell -File scripts/infra.ps1 reset    # إيقاف ومسح البيانات (بيسأل الأول)
```
| الخدمة | العنوان | ملاحظات |
|---|---|---|
| Postgres 16 | `127.0.0.1:5432` | قاعدة `balady` للمنصة، وقواعد منفصلة لـ Keycloak و Temporal |
| Keycloak | http://localhost:8180 | للهوية بس. realm اسمه `deraah`، ومستخدمين تجريبيين `*@deraah.test` بكلمة السر `KC_DEMO_PASSWORD` |
| Temporal | `localhost:7233`، والـ UI على http://localhost:8088 | namespace `balady` |
| SeaweedFS (S3) | http://localhost:8333 | bucket اسمه `documents`، والمفاتيح `S3_ACCESS_KEY` و `S3_SECRET_KEY` |
| Mailpit | http://localhost:8025 | SMTP على `localhost:1025` |

كل البورتات مربوطة على `127.0.0.1` بس، والإعداد ده للتطوير المحلي مش للإنتاج.

### Dashboard (Streamlit)
```powershell
python cli.py seed --reset                  # بيانات العرض — بيمسح كل الجداول في DATABASE_URL ويبنيها من الـ migrations
streamlit run dashboard/streamlit_app.py    # http://localhost:8501
```
`DATABASE_URL` في `.env.example` يشير إلى Postgres، فشغّل `infra.ps1 up` أولًا. الـ API والـ worker يرفضان `sqlite://` إلا مع `APP_ENV=test` (الاختبارات فقط)، أمّا لوحة Streamlit وأوامر الـ CLI فما زالت تقبل `DATABASE_URL=sqlite:///balady_watch.db` لنظرة سريعة من غير Docker.

الصفحات: الرئيسية (مؤشرات + "محتاج تتصرف النهارده")، جدول التراخيص بالفلاتر، رفع شهادة (يحتاج مزوّد LLM — شوف تحت)، التنبيهات + زرار "تشغيل الفحص".

### مزوّد الذكاء الاصطناعي (قراءة الشهادات)
بيتحدد من `LLM_PROVIDER` في `.env` — الافتراضي `gemini`. كلهم بنفس الـ prompt ونفس شكل الـ JSON.

| `LLM_PROVIDER` | المطلوب في `.env` | ملاحظات |
|---|---|---|
| `gemini` (افتراضي) | `GEMINI_API_KEY` (من https://aistudio.google.com/apikey)، اختياري `GEMINI_MODEL` | الافتراضي `gemini-3.8-flash`، بيقرأ صور و PDF |
| `anthropic` | `ANTHROPIC_API_KEY`، اختياري `CLAUDE_MODEL` | بيقرأ صور و PDF |
| `ollama` | `OLLAMA_HOST` (افتراضي `http://localhost:11434`)، `OLLAMA_MODEL` (افتراضي `qwen2.5vl`) | محلي ومن غير مفتاح: `ollama pull qwen2.5vl`. الـ PDF بتتحول أول صفحة منه لصورة |

اختبر الإعداد قبل ما تستخدمه:
```powershell
python cli.py test-llm      # بيبعت صورة بيضا صغيرة + طلب قصير ويقول شغال ولا لأ وليه
```

لو حصلت مشكلة بتظهر رسالة عربي بالسبب، وتحتها "تفاصيل تقنية" (في الـ Dashboard جوه expander، وفي الـ CLI تحت الرسالة). التفاصيل دي بتتسجل كمان في الـ log: في ترمينال Streamlit، أو في `balady_watch.log` للـ CLI. المفاتيح بتتشال من التفاصيل قبل ما تظهر أو تتسجل.

| السبب | الرسالة | API |
|---|---|---|
| مفتاح ناقص | `GEMINI_API_KEY غير مضبوط في ملف .env` | 502 |
| مفتاح غلط / ملوش صلاحية (400 API_KEY_INVALID, 401, 403) | مفتاح ... غير صحيح أو غير مفعّل | 502 |
| موديل مش موجود (404) | النموذج ... غير موجود — غيّر `GEMINI_MODEL` (أو `ollama pull`) | 502 |
| تجاوز الحد المجاني (429) | تجاوزت حد الطلبات أو الحصة المجانية | 429 |
| ملف كبير (قبل الإرسال: Gemini 20MB، Anthropic صور 5MB / PDF 32MB؛ أو 413 من المزوّد) | الملف كبير ... | 413 |
| الخدمة واقعة (5xx) / timeout / مفيش نت / Ollama مقفول | ... غير متاحة حاليًا | 502 |
| رد مش JSON | رد النموذج ليس JSON صالحًا | 502 |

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
python cli.py create-admin admin@deraah.test   # أول مدير نظام (مرة واحدة)
uvicorn api.main:app --reload                  # http://127.0.0.1:8000/docs
```
كل الـ endpoints محتاجة `Authorization: Bearer <access token>` من Keycloak (realm `deraah`).
Keycloak للهوية بس؛ الأدوار ونطاقها (كل الجهة / منطقة / فرع) في قاعدة بيانات المنصة،
والأدمن بيديرها من `/admin/*`، وكل تغيير بيتسجل في `audit_log`.
أول دخول لمستخدم بيتربط بحسابه في المنصة بالإيميل المؤكَّد؛ لو مالوش حساب بيتعمل له حساب من غير أي صلاحيات.
`seed` بيسجّل مستخدمين الـ demo بتوع Keycloak بأدوارهم (ماعدا الأدمن).

| Method | Path | الوصف |
|---|---|---|
| GET | `/me` | المستخدم الحالي وأدواره وصلاحياته |
| GET | `/regions` | المناطق |
| GET | `/branches` | الفروع (في نطاق المستخدم بس) |
| GET | `/licenses?status=active\|renewing\|expired` | التراخيص (مرتبة بتاريخ الانتهاء) |
| POST | `/licenses/upload` | form: `branch_code` + `file` (PDF/صورة) → استخراج بالـ AI وحفظ |
| POST | `/check` | تشغيل القواعد → تنبيهات + طابور تجديد |
| GET | `/renewal-jobs?status=` | طابور التجديد القديم (legacy) |
| GET | `/admin/roles` · `/admin/users` · `/admin/audit-log` | الأدمن: الأدوار، والمستخدمين، وسجل التغييرات |
| POST | `/admin/users` | تسجيل مستخدم مسبقًا بالإيميل |
| POST / DELETE | `/admin/users/{id}/roles[/{grant_id}]` | إعطاء / سحب دور بنطاق (global / region / branch) |

### Tests
```powershell
pytest
```

Structure:
- `app/models.py` — schema (companies, branches, licenses, alerts, renewal_jobs)
- `app/extractor.py` — vision LLM extraction via Gemini / Anthropic / Ollama (Hijri → Gregorian)
- `app/rules.py` — 90/60/30/7-day rules + civil-defense dependency check (pure)
- `app/services/` — DB use cases shared by CLI, API and dashboard (`checks`, `licenses`, `dashboard`, `importer`, `seed`)
- `dashboard/` — Streamlit dashboard (Arabic RTL)
- `api/` — FastAPI app
- `tests/` — pytest
- `web/` — production web frontend (later)
- `cli.py` — Typer CLI

Next: tenant scoping + auth on the API, WhatsApp alerts, UiPath Orchestrator queue push for `renewal_jobs`, dashboard in `web/`.
