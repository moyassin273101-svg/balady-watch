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

1. **صندوق مهامي (My Tasks):** كل مهامي مترتبة بالأولوية، وأنفّذ وأقفل من هنا
2. **الحالات (Cases):** Kanban و جدول، وتفاصيل كل حالة فيها Timeline للخطوات والمستندات والتعليقات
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
                                             │ REST (OpenAPI)
   Keycloak (SSO/MFA/AD) ◄─── FastAPI (Core API) ───► PostgreSQL
                                   │   │   │            SeaweedFS/S3 (المستندات)
                    ┌──────────────┘   │   └──────────────┐
                    ▼                  ▼                  ▼
            Temporal (Workflows)   Notification Svc    LLM Gateway
            - Case = Workflow      (Email/WhatsApp/    (Gemini / Claude /
            - Step = Activity       Teams via Apprise)  Ollama local)
            - Human wait = Signal
            - SLA = Timer
                    │
          ┌─────────┴──────────┐
          ▼                    ▼
   UiPath Orchestrator     Playwright Workers
   (Balady, Salama, D365)  (بوابات بسيطة/قراءة حالة)
```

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
regions, branches
assets            (id, branch_id, kind, number, issue_date, expiry_date, status, file_id)
                   -- كان اسمه licenses؛ kind = balady | civil_defense | commercial_register | ...
                   -- License فاضل alias لـ Asset في الكود عشان Streamlit
legacy_renewal_jobs (id, license_id, status, new_expiry_date, log, created_at)
                   -- renewal_jobs القديم بعد نقله من غير مسح؛ الحالات:
                   -- queued | waiting_approval | done | failed | cancelled | escalated
workflow_templates(id, kind, version, is_active)
template_steps    (id, template_id, seq, name, type, default_role, sla_hours,
                   requires_evidence, check_strategy, email_template_id)
assignment_rules  (id, step_key, scope_type(branch|region|global), scope_id,
                   user_id, backup_user_id, priority)
cases             (id, asset_id, template_id, temporal_workflow_id, state, opened_at, closed_at)
tasks             (id, case_id, step_id, assignee_id, state, due_at, completed_by,
                   completed_at, evidence_file_id, check_result, attempts)
approvals         (id, task_id, amount, decision, decided_by, decided_at, token)
documents/files   (id, case_id, kind, s3_key, uploaded_by, extracted_json)
notifications     (id, task_id, channel, to, subject, sent_at, status)
audit_log         (id, actor, action, entity, entity_id, before, after, at)
robot_runs        (id, task_id, orchestrator_job_id, status, screenshot_key, error)
```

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
| **P1 — الأساس** | Docker Compose (Postgres, SeaweedFS, Keycloak, Temporal, Mailpit) + نقل الـ models + Alembic + المستخدمين والأدوار | `docker compose up` يشغّل كل حاجة، والدخول بـ Keycloak |
| **P2 — محرك الحالات** | Templates + Steps + Temporal workflow + tasks بشرية + إيميل (Mailpit للتجربة) + "تم" + agent_check | Case بلدي تمشي من 90 يوم لحد الإغلاق، بروبوت mock وموظفين وهميين |
| **P3 — الصلاحيات والتعيين** | Assignment Matrix + التفويض + Casbin + Audit | الأدمن يغيّر المسؤول، والمهام الجديدة تروح للشخص الجديد |
| **P4 — الواجهة** | Next.js/Refine: My Tasks و Cases و Assets و Admin (بدل Streamlit) | القسم يقدر يشتغل من الواجهة بس |
| **P5 — بلدي حقيقي** | ربط UiPath Orchestrator + تعديل Balady_License | تجديد حقيقي لفرع تجريبي |
| **P6 — الدفاع المدني + السجل** | روبوتات سلامة + Wathq للسجل التجاري | |
| **P7 — العقود** | صيانة ونظافة + Dynamics 365 + ردود الموردين بالـ LLM | |
| **P8 — SaaS** | Multi-tenant + الفوترة + الاستضافة + Monitoring | جاهز لعميل خارجي |
