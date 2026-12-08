# Balady Watch — Licensing Operations Platform (Design v2)

> منصة SaaS يشتغل منها قسم التراخيص بالكامل: الـ Agent يدير دورة التجديد،
> والروبوتات تنفّذ خطوات البوابات، والموظفين يستلموا المهام اللي محتاجة تدخل بشري بالإيميل.
> وبعد ما الموظف يخلّص مهمته، الـ Agent يتحقق منها بنفسه ويكمل الدورة.

---

## 1. النطاق

| النوع | أمثلة | قناة التنفيذ |
|---|---|---|
| تراخيص حكومية | رخصة بلدي، الدفاع المدني (سلامة)، السجل التجاري، اللوحات | بوابات (نفاذ) ← RPA |
| عقود تشغيلية | صيانة، نظافة، مكافحة حشرات، صيانة أنظمة الإطفاء | إيميل المورد + Dynamics 365 |
| مستندات داعمة | عقد الإيجار، شهادات الصيانة، التأمين | رفع واعتماد داخل المنصة |

**القاعدة:** أي ترخيص أو عقد باقي عليه **90 يوم أو أقل** تبدأ دورة تجديده تلقائيًا.

## 2. المفاهيم الأساسية

| المفهوم | المعنى |
|---|---|
| **Asset** | الحاجة اللي ليها تاريخ انتهاء (ترخيص، عقد، مستند) وتابعة لفرع |
| **Workflow Template** | خطوات تجديد نوع معين (مثلًا "تجديد رخصة بلدي")، والأدمن يقدر يعدّلها |
| **Step** | خطوة واحدة جوه الـ template، ونوعها واحد من 4 (تحت) |
| **Case** | تجديد فعلي لـ Asset معين، وماشي على template |
| **Task** | خطوة شغالة دلوقتي في Case، ومتعيّنة لروبوت أو لشخص |
| **Renewal Agent** | الـ Agent اللي بيدير الـ Case: يقرر الخطوة اللي بعدها، وينفّذ `agent_check`، ويطلب روبوت أو مهمة بشرية. بيشتغل بـ tools محددة بس (Agent Core، `agents/renewal/`) |
| **Agent Step** | قرار واحد للـ Agent: الوقت، والـ tool، وملخص عربي قصير للسبب (جاهز للعرض)، والقرار، ودرجة الثقة. بيتسجل ويبان لايف في صفحة الحالة |
| **Robot Run** | تشغيلة روبوت واحدة لخطوة `robot` (UiPath أو mock) عن طريق RPA Bridge (`orchestrator/`)، وفيها خطوات الروبوت وصورة شاشة لكل خطوة |

### أنواع الخطوات

| النوع | مين بينفّذ | مثال |
|---|---|---|
| `robot` | روبوت UiPath أو Playwright | تقديم طلب التجديد في بلدي |
| `human` | موظف، وبيوصله إيميل بالتفاصيل | رفع عقد إيجار جديد، أو سداد الفاتورة |
| `approval` | صاحب صلاحية (موافق / رفض) | اعتماد مبلغ الرسوم أو عرض المورد |
| `agent_check` | الـ Agent (قواعد + LLM + روبوت قراءة) | التحقق إن السداد تم فعلًا على البوابة |

**نمط المهمة البشرية** (الطلب الأساسي):
```
human task ─► إيميل للمسؤول بالتفاصيل ─► الموظف ينفّذ ويضغط "تم" (ويرفع إثبات لو مطلوب)
           ─► agent_check: الروبوت يدخل البوابة أو الـ LLM يقرا المستند ويتأكد
               ├─ اتأكد ─► يكمل للخطوة اللي بعدها
               └─ ماتأكدش ─► يرجّع المهمة للموظف بسبب واضح (وبعد مرتين تتصعّد)
```

### حدود الـ Agent (P2)

- الـ Agent **مالوش** أي tool للدفع، أو قبول الشروط والإقرارات، أو المسح (delete). ده بيتأكد بـ test بيفشل لو اتضاف tool من دول للـ registry.
- لو درجة ثقة القرار أقل من `AGENT_MIN_CONFIDENCE` (من الـ env)، الـ Agent مايكمّلش لوحده: بيعمل مهمة بشرية بالسبب.
- خطوات تجديد بلدي في P2 متعرّفة في الكود **كـ data structure (قائمة خطوات)**، بنفس أعمدة `template_steps`، عشان تتنقل للجدول بعدين من غير إعادة كتابة.
- المهمة البشرية بتروح لـ `branch_officer` بتاع فرع الأصل، ولو مفيش يبقى `licensing_manager`؛ ومهمة السداد للـ `accountant`؛ والـ `approval` بيرد عليه إنسان دايمًا.
- كل قرار للـ Agent بيتسجل كـ Agent Step (والـ traces الكاملة في Langfuse لو شغال).

## 3. مثال Template: تجديد رخصة بلدي

| # | الخطوة | النوع | الدور الافتراضي | SLA |
|---|---|---|---|---|
| 1 | فحص المتطلبات (إيجار، دفاع مدني، سجل) | agent_check | — | فوري |
| 2 | استكمال المستندات الناقصة (لو فيه) | human | مسؤول الفرع | 5 أيام |
| 3 | الدخول وتقديم طلب التجديد | robot | — | يوم |
| 4 | موافقة نفاذ | human | مسؤول الحساب | 5 دقايق |
| 5 | اعتماد الرسوم | approval | المدير المالي | يومين |
| 6 | السداد عبر سداد | human | المحاسب | يومين |
| 7 | التحقق من السداد على البوابة | agent_check (robot) | — | يوم |
| 8 | متابعة الطلب يوميًا لحد الإصدار | robot | — | حسب البلدية |
| 9 | تنزيل الرخصة الجديدة وتحديث تاريخ الانتهاء | robot + LLM | — | فوري |
| 10 | إغلاق الحالة وأرشفة المستندات | agent_check | — | فوري |

وعلى نفس الشكل: `civil_defense_renewal`، و`cr_renewal`، و`maintenance_contract_renewal`، و`cleaning_contract_renewal`.

## 4. الصلاحيات (RBAC) والتعيين

**الأدوار:**
| الدور | يقدر يعمل إيه |
|---|---|
| `admin` | المستخدمين، والأدوار، والـ templates، وتعيين المسؤولين، والإعدادات |
| `licensing_manager` | يشوف كل الحالات، ويعيد التعيين، ويصعّد، ويقفل |
| `regional_manager` | حالات منطقته بس، ويعتمد |
| `finance_approver` | اعتماد المبالغ |
| `accountant` | مهام السداد |
| `branch_officer` | مهام فرعه بس (مستندات، نفاذ) |
| `procurement` | عقود الموردين وطلبات الشراء |
| `robot_operator` | تشغيل الروبوتات attended من جهازه (واحد بس لكل حساب بوابة: `portal_accounts.robot_operator_user_id`) |
| `viewer` | قراءة بس (للإدارة العليا) |

**التعيين بيتحدد بالترتيب ده (أول قاعدة تنطبق هي اللي تمشي):**
1. تعيين يدوي على الـ Case نفسها
2. قاعدة للفرع (مثلًا: فرع RYD-001، خطوة "نفاذ" ← أحمد)
3. قاعدة للمنطقة أو المدينة
4. الدور الافتراضي في الـ template

**شاشة الأدمن (Assignment Matrix):** صفوف = نوع الخطوة، وأعمدة = المنطقة أو الفرع، وفي كل خانة الشخص المسؤول + البديل.
- تغيير المسؤول يطبّق على المهام الجديدة، ومعاه اختيار "نقل المهام المفتوحة كمان".
- **التفويض:** لو الموظف في إجازة، مهامه تتحول لبديله تلقائيًا في الفترة اللي محددها.
- كل تغيير في الصلاحيات أو التعيين بيتسجل في Audit Log.

## 5. الإيميلات والتصعيد

**إيميل المهمة** فيه:
- العنوان: `[BW-CASE-000123] مطلوب: سداد رسوم رخصة بلدي — فرع العليا`
- الفرع، والترخيص، وتاريخ الانتهاء، والأيام المتبقية
- المطلوب بالظبط، خطوة بخطوة، والمستندات المرفقة
- آخر موعد (SLA)
- زرار **"فتح المهمة"** (لينك آمن) وزرار **"تم التنفيذ"**

**التذكير والتصعيد:**
| الوقت | الإجراء |
|---|---|
| 50% من الـ SLA | تذكير للمسؤول |
| 100% | تذكير + نسخة للمدير المباشر |
| 150% | تصعيد لمدير التراخيص، والمهمة تبان حمرا |
| الترخيص باقي عليه ≤ 7 أيام | تنبيه يومي للإدارة لحد ما الحالة تقفل |

**ردود الإيميل:** لو الموظف رد على الإيميل بمرفق (مثلًا إيصال السداد)، المنصة تربطه بالمهمة عن طريق رقم الـ Case اللي في العنوان، وتشغّل `agent_check`.

## 6. شاشات المنصة (القسم كله بيشتغل منها)

0. **لوحة المتابعة (Dashboard):** مؤشرات (أصول في نافذة الـ 90 يوم، وحالات شغالة، ومهام متأخرة، ومهام مستنية بشر) + جدول الأصول — للإدارة
1. **صندوق مهامي (My Tasks):** كل مهامي مترتبة بالأولوية، وأنفّذ وأقفل من هنا
2. **الحالات (Cases):** Kanban و جدول، وتفاصيل كل حالة فيها Timeline للخطوات والمستندات والتعليقات، ولوحة لايف لخطوات الـ Agent، ولوحة الروبوت (خطواته وصور الشاشة)
3. **الأصول (Assets):** كل التراخيص والعقود والمستندات، وتاريخ الانتهاء
4. **الفروع:** ملف كامل لكل فرع
5. **التقويم:** كل الانتهاءات الجاية
6. **التقارير:** متوسط مدة التجديد، والتأخير حسب الخطوة والشخص، والغرامات اللي اتجنبت
7. **الأدمن:** المستخدمين، والأدوار، و Assignment Matrix، ومحرر الـ templates، وقوالب الإيميل، والتفويضات
8. **Audit Log:** كل حدث، مين عمله وإمتى

## 7. المعمارية

```
                 ┌───────────── Web App (Next.js + Refine) ─────────────┐
                 │  My Tasks • Cases • Assets • Reports • Admin (RBAC)   │
                 └───────────────────────────┬───────────────────────────┘
                                             │ REST (OpenAPI) + SSE (لايف)
   Keycloak (SSO/MFA/AD) ◄─── FastAPI (Core API) ───► PostgreSQL
                                   │   │   │            SeaweedFS/S3 (المستندات + صور الروبوت)
                    ┌──────────────┘   │   └──────────────┐
                    ▼                  ▼                  ▼
            Temporal (Workflows)   Notification Svc    LLM Gateway ──► Langfuse (traces،
            - Case = Workflow      (Email/WhatsApp/    (Gemini / Claude /   اختياري)
            - Step = Activity       Teams via Apprise)  Ollama local)
            - Human wait = Signal                          ▲
            - SLA = Timer                                  │
                    │                                      │
                    ├──────────► Agent Core (agents/renewal/)
                    │            - يقرر الخطوة + agent_check
                    │            - tools محددة، من غير دفع/قبول شروط/مسح
                    │            - ثقة < AGENT_MIN_CONFIDENCE ◄ مهمة بشرية
                    ▼
          RPA Bridge (orchestrator/)
          - يجهّز Robot Run + قفل حساب البوابة + طابور
          - يستقبل callbacks الروبوت + صور الشاشة
          - token لكل تشغيلة (SHA-256 بس في الـ DB)
                    │
          ┌─────────┼─────────────────────────┬──────────────────┐
          ▼         ▼                         ▼                  ▼
   Web App ─► Robot JS ─► UiPath Robot   Mock Robot        UiPath Orchestrator
   (زرار "تشغيل الروبوت")  (attended،     (نفس العقد،       queue (unattended —
                          على جهاز الموظف) للتطوير والعرض)   بعدين، مش أولوية)
```

**Agent Core + RPA Bridge (P2):**
- **Temporal** هو اللي ماسك الـ Case: كل خطوة activity. خطوة `agent_check` بتنادي Agent Core، وخطوة `robot` بتنادي RPA Bridge، وخطوة `human`/`approval` بتستنى signal.
- **Agent Core** (`agents/renewal/`): بيستخدم LLM Gateway الموجود (`LLM_PROVIDER`) مع tools محددة (قراءة الأصل والمستندات، وفحص الاعتماديات من `app/rules.py`، وطلب Robot Run، وإنشاء مهمة بشرية). كل قرار بيتسجل في `agent_steps`.
- **RPA Bridge** (`orchestrator/`): الروبوتات **attended** (UiPath Assistant على جهاز الموظف). كل خطوة `robot` ليها زرار "تشغيل الروبوت" مربوط بـ `robot_definitions`، وبيظهر بس لـ **robot operator واحد** لكل حساب بوابة (`portal_accounts.robot_operator_user_id`، إعداد أدمن، ودور `robot_operator`)، وهو صاحب الجهاز اللي عليه UiPath Assistant. المنصة شغالة على **HTTPS**. التاب اللي شغّل الروبوت بيبعت heartbeat؛ لو اتقفل (beacon أو انقطاع الـ heartbeat) الـ run يتسجل `failed` بكود `TAB_CLOSED` والقفل على الحساب يتفك، والخطوة الجاية للوكيل `check_status` قبل أي تقديم جديد. وفيه صفحة **robot diagnostics** (حالة الحساب والقفل والطابور والتعريفات والإعدادات، وفحوصات Robot JS على جهاز الـ operator). الزرار بينادي `POST /tasks/{id}/robot-run`، والـ Bridge يعمل `robot_run` بـ callback token ويرجّع اسم الـ process والـ input arguments، والمتصفح يشغّله على الروبوت المحلي بـ **UiPath Robot JavaScript SDK** (البحث والقرار في `DECISIONS.md`). Orchestrator مايقدرش يشغّل روبوت attended، فوضع **unattended + queue** فاضل في التصميم (`mode`) لبعدين. `MockRobotClient` بيطبّق نفس العقد على السيرفر للتطوير والعرض. عقد الروبوت في `docs/rpa/BALADY_ROBOT_CONTRACT.md`.
- **حساب البوابة والقفل:** حساب بلدي واحد (`balady_main`) لكل السجلات التجارية، في `portal_accounts`. تشغيلة واحدة بس `ready`/`running` على الحساب في نفس الوقت (unique index جزئي)، والباقي `queued` في طابور بيظهر في الواجهة. كل موافقات نفاذ بتروح لصاحب الحساب (إعداد في الأدمن)، وبيتبلّغ قبل ما الروبوت يبدأ. فورم التجديد مفيهوش تعهدات، فمفيش خطوة قبول شروط.
- **اللايف:** كل Agent Step وكل خطوة روبوت وكل تغيير في مهمة بيتكتب في `case_events`، والـ API بيبعته للواجهة بـ SSE (`GET /cases/{id}/events/stream`).
- **Langfuse** للـ traces بتاعة الـ LLM، شغال بـ compose profile (`infra.ps1 up -Observability`) على port 3001، ومش مطلوب للتشغيل العادي.

**الهوية والصلاحيات:** Keycloak للهوية بس (الدخول، وكلمة السر، و MFA، وبعدين ربط Active Directory). أما الأدوار (`roles` و `user_roles`)، ونطاق كل مستخدم (فروع/مناطق)، و `assignment_rules` و `delegations`، فكلها في قاعدة بيانات المنصة وبتتطبق بـ Casbin، عشان الأدمن يغيّرها من شاشة في المنصة من غير ما يدخل Keycloak.

**ليه Temporal؟** الـ Case ممكن تفضل شغالة 90 يوم، وتستنى البشر أيام، وتعمل retry، وتتصعّد بتايمر. Temporal بيحفظ حالة كل workflow، فلو السيرفر وقع بيكمل من نفس النقطة، وده بالظبط اللي المشروع محتاجه.

## 8. المكونات المفتوحة المصدر (GitHub)

| الوظيفة | الأداة | Repo |
|---|---|---|
| Workflow engine | **Temporal** | temporalio/temporal + temporalio/sdk-python |
| الهوية والدخول (SSO / Active Directory) | **Keycloak** | keycloak/keycloak |
| الصلاحيات الدقيقة | **Casbin** | casbin/pycasbin |
| Backend | **FastAPI** + SQLAlchemy + Alembic | fastapi/fastapi |
| Frontend / لوحة الإدارة | **Refine** (React) أو Next.js | refinedev/refine |
| قاعدة البيانات | **PostgreSQL** | postgres/postgres |
| تخزين المستندات | **SeaweedFS** (S3 API، والكود بيكلم S3 بس) | seaweedfs/seaweedfs |
| الإشعارات | **Apprise** | caronc/apprise |
| قوالب الإيميل | **Jinja2** + **MJML** | pallets/jinja, mjmlio/mjml |
| أتمتة متصفح مفتوحة | **Playwright** | microsoft/playwright-python |
| OCR محلي للعربي | **PaddleOCR** / **Surya** | PaddlePaddle/PaddleOCR, VikParuchuri/surya |
| تحويل المستندات | **Docling** | docling-project/docling |
| LLM محلي | **Ollama** | ollama/ollama |
| التاريخ الهجري | **hijridate** | dralshehri/hijridate |
| التقارير | **Metabase** | metabase/metabase |
| المراقبة | **Grafana** + **Prometheus** | grafana/grafana |
| تتبع الأخطاء | **GlitchTip** (بديل Sentry مفتوح) | glitchtip |
| التشغيل | **Docker Compose** (ثم Kubernetes) | docker/compose |

راجع رخصة كل أداة قبل البيع كـ SaaS. بعضها رخصته AGPL أو فيها شروط على الاستضافة لعملاء خارجيين (مثلًا Metabase، وده سبب اختيار SeaweedFS بدل MinIO)، فلازم تتراجع مع القانونية.

**UiPath** فاضل هو المكوّن التجاري الوحيد، للبوابات اللي محتاجة نفاذ والروبوت عندك أصلًا. وPlaywright بديل مفتوح للخطوات البسيطة.

## 9. نموذج البيانات (المختصر)

كل الجداول (ما عدا `tenants` نفسه) فيها `tenant_id` من P1. فيه tenant واحد بس دلوقتي (`deraah`).

```text
tenants, users, roles, user_roles, delegations
regions           (id, code, name)
branches          (id, region_id, code, name, city, ...)   -- region_id من P1
assets            (id, branch_id, kind, number, issue_date, expiry_date, status, file_id)
                   -- كان اسمه licenses؛ kind = balady | civil_defense | commercial_register | ...
                   -- License فاضل alias لـ Asset في الكود عشان Streamlit
legacy_renewal_jobs (id, license_id, status, new_expiry_date, log, created_at)
                   -- renewal_jobs القديم بعد نقله من غير مسح؛ الحالات:
                   -- queued | waiting_approval | done | failed | cancelled | escalated
workflow_templates(id, kind, version, is_active)
template_steps    (id, template_id, seq, key, name, type, default_role, sla_minutes,
                   requires_evidence, check_strategy, email_template_id)
assignment_rules  (id, step_key, scope_type(branch|region|global), scope_id,
                   user_id, backup_user_id, priority)
cases             (id, asset_id, template_id, temporal_workflow_id, state, opened_at, closed_at)
                   -- state: open | in_progress | waiting_human | escalated | closed | cancelled
                   -- ref (BW-CASE-000123) محسوب من id ومش متخزن
                   -- Case مفتوحة واحدة بس لكل أصل (unique جزئي على asset_id للحالات المفتوحة)
tasks             (id, case_id, step_id, assignee_id, state, assigned_at, due_at, completed_by,
                   completed_at, note, evidence_file_id, check_result, attempts)
                   -- state: pending | assigned | submitted | checking | done | rejected |
                   --        escalated | cancelled | skipped
                   -- sla_ratio = (now - assigned_at) / (due_at - assigned_at)؛ overdue = sla_ratio >= 1
                   -- محاولات agent_check بتتعد في attempts على نفس الـ task
approvals         (id, task_id, amount, decision, decided_by, decided_at, token_hash)
documents/files   (id, case_id, kind, s3_key, filename, content_type, size, uploaded_by,
                   uploaded_at, extracted_json)
notifications     (id, task_id, channel, to, subject, sent_at, status)
audit_log         (id, actor, action, entity, entity_id, before, after, at)
portal_accounts   (id, key, display_name_ar, portal, credential_asset, nafath_owner_user_id,
                   robot_operator_user_id)
                   -- balady_main: حساب بلدي واحد لكل السجلات؛ صاحب نفاذ والـ robot operator
                   -- إعدادات أدمن (audited)
robot_definitions (id, key, display_name_ar, uipath_process_name, action,
                   mode(attended|unattended), provider(uipath|mock), step_key, account_key)
robot_runs        (id, case_id, task_id, robot_definition_id, portal_account_id, action,
                   requested_by, status, callback_token_hash, launch_token_hash,
                   ready_at, started_at,
                   finished_at, last_callback_at, last_heartbeat_at, orchestrator_ref,
                   result_json,
                   error_code, error)
                   -- status: queued | ready | running | done | failed | expired | cancelled
                   -- قفل الحساب: unique جزئي على portal_account_id لما status in (ready, running)
                   -- orchestrator_ref = reference الـ queue item (unattended بس)
robot_run_steps   (id, run_id, seq, name, status, screenshot_key, message, at)
                   -- status: queued | running | success | failed؛ (run_id, seq) unique
agent_steps       (id, case_id, task_id, at, tool, summary_ar, decision, confidence,
                   input_json, output_json, trace_id)
                   -- decision: approved | rejected | retry | info | handoff_human
                   -- summary_ar: سطر أو اتنين بالعربي جاهزين للعرض (مش الـ chain of thought)
case_events       (id, case_id, at, type, payload_json)
                   -- type: agent_step | robot_step | robot_run | task | case
                   -- outbox للـ SSE؛ الـ id بيتبعت كـ SSE id عشان Last-Event-ID
                   -- payload_json فيه ids بس (إيه اللي اتغير)، والبيانات بتترندر وقت الإرسال
                   -- بنفس شكل الـ REST وحسب صلاحية القارئ
```

كل الـ tokens (لينكات الإيميل، و callbacks الروبوت، والاعتمادات) بتتخزن SHA-256 بس.

## 10. الأمان

- الدخول بـ Keycloak (ممكن يتربط بـ Active Directory بتاع الشركة) + MFA للأدمن والمالية
- كل API endpoint بيتحقق من الصلاحية بـ Casbin، وموظف الفرع يشوف فرعه بس
- لينكات الإيميل: token لمرة واحدة، وصلاحيته محدودة، ومربوط بالمستخدم
- بيانات دخول البوابات في UiPath Assets، ومفيش أي كلمة سر في الكود
- **الدفع دايمًا بإيد إنسان** صاحب صلاحية، والمنصة بس بتجهّز وتتحقق
- Audit log ميتعدلش ولا يتمسح
- استضافة داخل السعودية (PDPL)، وتشفير المستندات

## 11. مراحل التنفيذ

| المرحلة | المحتوى | معيار الانتهاء |
|---|---|---|
| **P1 — الأساس** ✅ | Docker Compose (Postgres, SeaweedFS, Keycloak, Temporal, Mailpit) + نقل الـ models + Alembic + المستخدمين والأدوار (Casbin + Audit) | `docker compose up` يشغّل كل حاجة، والدخول بـ Keycloak |
| **P2 — Agent Core + RPA Bridge** (شريحة بلدي كاملة) | الـ PRs تحت بالترتيب، واحد واحد | Case بلدي تمشي من 90 يوم لحد الإغلاق بالـ Agent وروبوت mock (أو UiPath التجريبي) وموظفين وهميين، والإدارة شايفة الجداول ولوحة الـ Agent لايف |
| **P3 — الواجهة** | Next.js/Refine: Dashboard و My Tasks و Cases و Assets و Admin (بدل Streamlit)، على الـ API الحقيقي | القسم يقدر يشتغل من الواجهة بس |
| **P4 — الصلاحيات المتقدمة** | Assignment Matrix + التفويض (`assignment_rules`, `delegations`) | الأدمن يغيّر المسؤول، والمهام الجديدة تروح للشخص الجديد |
| **P5 — بلدي حقيقي (pilot)** | UiPath Orchestrator إنتاج + Balady_License المعدّل حسب `docs/rpa/BALADY_ROBOT_CONTRACT.md` | تجديد حقيقي لفرع تجريبي |
| **P6 — الدفاع المدني + السجل** | روبوتات سلامة + Wathq للسجل التجاري | |
| **P7 — العقود** | صيانة ونظافة + Dynamics 365 + ردود الموردين بالـ LLM | |
| **P8 — SaaS** | Multi-tenant + الفوترة + الاستضافة + Monitoring | جاهز لعميل خارجي |

**P2 بالتفصيل** (كل PR بيتفتح بعد merge اللي قبله؛ عقد الـ API في `docs/API_CONTRACT_P2.md`):

| PR | المحتوى | الـ endpoints |
|---|---|---|
| P2.0 `feat/backend-p2-docs` | الوثائق دي + عقد الـ API + عقد روبوت بلدي | — |
| P2.1 case-model | `workflow_templates`/`template_steps` + قائمة خطوات بلدي في الكود + `cases`/`tasks` + فتح Case عند ≤ 90 يوم | `GET /assets`، `GET /dashboard/summary`، `GET /cases`، `GET /cases/{id}` |
| P2.2 rpa-bridge | `portal_accounts` + `robot_definitions` + `robot_runs`/`robot_run_steps` + قفل الحساب والطابور + Robot JS (attended) + mock + callbacks الروبوت + صور الشاشة في S3 | `POST /tasks/{id}/robot-run`، `POST /robot-runs/{id}/launch`، `/cancel`، `/heartbeat`، `/abandon`، `GET /portal-accounts/{key}/queue`، `GET /robots/diagnostics`، `GET /cases/{id}/robot-runs`، `POST /rpa/runs/{id}/steps`، `/files`، `/result` |
| P2.3 (أ) agent-read-api | `agent_steps` + `case_events` + الـ endpoints اللي الواجهة بتقراها + بيانات demo في الـ seed (عشان الواجهة تربط قبل منطق الـ Agent) | `GET /cases/{id}/agent-steps`، `GET /me/tasks`، `GET /cases/{id}/events/stream` (SSE) |
| P2.3 (ب) agent-core | `agents/renewal/` + tools + حد الثقة + test إن مفيش tool دفع/قبول شروط/مسح (Pydantic AI + Langfuse) | — |
| P2.4 temporal-engine | Case = Temporal workflow (`workflows/`): قواعد الخطوات في `app/services/engine.py`، والـ relay بيصحّي الـ workflow من `case_events`، والعامل `python cli.py worker` | — |
| P2.5 human-tasks | مهام بشرية + إيميل (Mailpit) + "تم" + الإثبات + التذكير والتصعيد | `POST /tasks/{id}/complete`، `POST /tasks/{id}/decide`، `POST /documents` |
| P2.6 e2e-demo | سيناريو كامل + seed للعرض + Langfuse (`-Observability`) | — |
