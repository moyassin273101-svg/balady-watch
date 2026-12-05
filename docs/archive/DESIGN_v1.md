# Balady Watch — Renewal Agent Design (v1)

> الهدف: Agent يراقب التراخيص والعقود، ويبدأ التجديد بنفسه عن طريق روبوتات UiPath،
> ويقف فقط عند نفاذ والدفع والاعتماد ليطلب موافقة بشرية.

---

## 1. النطاق

| # | العملية | القناة | المنفّذ |
|---|---|---|---|
| 1 | تجديد رخصة بلدي | بوابة بلدي (نفاذ) | Robot `Balady_Renew` (مبني على Balady_License) |
| 2 | تجديد شهادة الدفاع المدني | منصة سلامة (نفاذ) | Robot `CivilDefense_Renew` |
| 3 | تجديد عقد الصيانة | إيميل المورد + Dynamics 365 (طلب شراء) | Robot `Contract_Renew` (type=maintenance) |
| 4 | تجديد عقد النظافة | إيميل المورد + Dynamics 365 (طلب شراء) | Robot `Contract_Renew` (type=cleaning) |

خارج النطاق في v1: الدفع التلقائي من غير موافقة، فتح حسابات جديدة، التعامل مع زيارات التفتيش.

## 2. المبادئ

1. **الـ Agent بيقرر، والروبوت بينفّذ.** القرار في Python، والتنفيذ على البوابات في UiPath.
2. **Human-in-the-loop إجباري** في 3 نقاط: موافقة نفاذ، الدفع، واعتماد عقد أو طلب شراء.
3. **Idempotent:** نفس الـ Job مايتنفذش مرتين. كل Job ليه `reference` فريد، والروبوت بيتأكد من البوابة قبل ما يقدّم طلب جديد.
4. **كل خطوة متسجّلة** بالوقت والحالة وسكرين شوت ورسالة البوابة.
5. **يبدأ بدري:** يبدأ التجديد قبل الانتهاء بـ 60 يوم، و7 أيام هي التصعيد الأخير.

## 3. المعمارية

```
Scheduler (APScheduler, 06:00 daily)
        │
        ▼
Renewal Agent (Python)  ── LLM: فحص المتطلبات، قراءة الرفض، قراءة الرخصة الجديدة
        │  create job
        ▼
PostgreSQL / SQLite ──► Orchestrator Client ──► UiPath Orchestrator Queues
        ▲                                              │
        │  status callbacks (REST: /robot/jobs/{id})   ▼
        └──────────────────────────────────── Robots (Unattended)
        │
        ▼
Approvals Service ──► WhatsApp / Email / Dashboard  [موافق] [رفض]
```

### المكونات (داخل الـ repo)

```
app/
  agent/
    planner.py          # يقرر: نجدد إيه ونصعّد إيه
    requirements.py     # فحص المتطلبات قبل التجديد (rules + LLM)
    rejection.py        # LLM يقرا سبب رفض البوابة ويقترح الحل
  orchestrator/
    client.py           # UiPath Orchestrator API (OAuth, AddQueueItem, GetQueueItem)
    queues.py           # mapping: process -> queue name + payload schema
  approvals/
    service.py          # إنشاء طلب موافقة، انتهاء صلاحيته، تسجيل القرار
    channels/whatsapp.py, email.py
  jobs/
    state_machine.py    # الحالات والانتقالات المسموحة
api/
  routes/robot.py       # endpoints للروبوت يبلّغ الحالة
  routes/approvals.py   # موافقة/رفض (لينك من الواتساب)
dashboard/views/jobs.py # Kanban للـ jobs + أزرار الموافقة
```

## 4. نموذج البيانات (إضافات)

```text
contracts            id, branch_id, type(maintenance|cleaning), vendor_name, vendor_email,
                     contract_no, start_date, end_date, monthly_value, d365_vendor_id, status

renewable            (view أو جدول موحّد) يجمع licenses + contracts بـ:
                     kind, ref_id, branch_id, expiry_date

renewal_jobs         id, kind(balady|civil_defense|maintenance|cleaning), ref_id, branch_id,
                     reference(unique), state, attempt, queue_item_id, portal_request_no,
                     fee_amount, last_error, created_at, updated_at

job_events           id, job_id, from_state, to_state, actor(agent|robot|user:<id>),
                     message, screenshot_path, created_at

approvals            id, job_id, type(nafath|payment|contract), amount, details_json,
                     status(pending|approved|rejected|expired), requested_to,
                     decided_by, decided_at, expires_at, token(unique, one-time)

documents            id, branch_id, type(lease|cr|civil_defense|...), expiry_date, file_path
```

## 5. الـ State Machine

```
queued
  └─► checking_requirements ──(ناقص مستند)──► blocked_missing_docs ──► (المستند اتضاف) ──► queued
        └─► dispatched (اتحط في Orchestrator Queue)
              └─► waiting_nafath ──(approval)──► submitting
                    └─► submitted ──► waiting_payment_approval ──(approved)──► paying
                          └─► under_review ──► done ✅
                                └─► rejected_by_portal ──► (LLM يقرا السبب) ──► blocked / queued
any state ──(exception)──► failed ──(attempt < 3)──► queued
                                 └─(attempt = 3)──► escalated
```

العقود (صيانة ونظافة):
```
queued ► checking_requirements ► vendor_contacted ► waiting_vendor_quote
       ► waiting_contract_approval ► po_created (D365) ► done
```

القواعد:
- مفيش انتقال إلا من الجدول ده، وأي انتقال تاني يتسجل ويترفض.
- `waiting_*` ليها timeout. لو عدّى، الحالة تبقى `escalated` ويتبعت تنبيه للمدير.

## 6. منطق الـ Agent (planner)

| الأيام المتبقية | الإجراء |
|---|---|
| 90 | فحص المتطلبات بس، ويتبعت تذكير لو في حاجة ناقصة |
| 60 | إنشاء `renewal_job` (لو مفيش job مفتوح لنفس العنصر) |
| 30 | لو الـ job لسه مخلصش: تصعيد لمدير المنطقة |
| 7 | آخر محاولة: retry فوري + تنبيه أحمر للإدارة |
| < 0 | `expired`: تنبيه يومي لحد ما يخلص |

الترتيب والاعتماديات:
- **بلدي يحتاج دفاع مدني ساري.** لو الدفاع المدني بينتهي قبل بلدي، يتجدد هو الأول، والـ job بتاع بلدي يستنى (`depends_on`).
- **عقد الإيجار** لازم يكون ساري، وإلا يبقى `blocked_missing_docs`.

## 7. عقد الـ Queue مع UiPath

اسم الـ Queue لكل عملية: `BW_Balady_Renew`, `BW_CivilDefense_Renew`, `BW_Contract_Renew`

```json
{
  "Reference": "BW-JOB-000123",
  "SpecificContent": {
    "job_id": 123,
    "kind": "balady",
    "branch_code": "RYD-001",
    "license_no": "4012345678",
    "unified_no": "70xxxxxxxx",
    "callback_url": "https://<api>/robot/jobs/123",
    "callback_token": "<per-job secret>"
  },
  "Priority": "High",
  "DeferDate": null,
  "DueDate": "2027-01-10T00:00:00Z"
}
```

الروبوت يبلّغ الحالة على `POST /robot/jobs/{id}/events`:
```json
{ "state": "waiting_nafath", "message": "طلب نفاذ اتبعت", "nafath_number": "42",
  "portal_request_no": null, "fee_amount": null, "screenshot_b64": "..." }
```
ولما يوصل لنقطة موافقة، يستنى (polling) على `GET /robot/jobs/{id}/approval` لحد `approved` أو `rejected`.
الروبوت يتبع REFramework: retry للأخطاء التقنية (System Exception) وعدم retry لأخطاء البيزنس (Business Rule Exception).

## 8. خطوات كل روبوت

**Balady_Renew**
1. Login بنفاذ ← يبلّغ `waiting_nafath` بالرقم اللي ظاهر ← يستنى الموافقة
2. يفتح المنشأة ← الرخص ← يتأكد إن مفيش طلب تجديد مفتوح (idempotency)
3. تجديد ← يراجع البيانات ← يرفع المستندات المطلوبة من `documents`
4. تقديم ← يسجّل رقم الطلب ← يقرا الرسوم ← `waiting_payment_approval`
5. بعد الموافقة: يوصل لصفحة سداد وينسخ رقم الفاتورة ← **الدفع يتم من صاحب الصلاحية المالية** (v1)
6. متابعة يومية لحالة الطلب ← لما يتصدر: ينزّل الرخصة PDF ← `done`
7. الـ Agent يقرا الرخصة الجديدة بالـ LLM ويحدّث `expiry_date`

**CivilDefense_Renew**: نفس الهيكل على منصة سلامة، ومعاه رفع شهادات صيانة أنظمة الإطفاء من `documents`.

**Contract_Renew** (صيانة / نظافة)
1. يجمّع بيانات العقد وأداء المورد (اختياري: عدد البلاغات)
2. يبعت إيميل للمورد بطلب تجديد وعرض سعر (قالب ثابت + رقم مرجعي في العنوان)
3. يتابع صندوق الوارد ← الـ LLM يستخرج السعر والمدة من الرد
4. `waiting_contract_approval`: المدير يشوف المقارنة بالسعر القديم ويوافق
5. ينشئ Purchase Requisition أو PO في Dynamics 365 ← يرفق العرض ← `done`

## 9. الموافقات (Human-in-the-loop)

- كل موافقة ليها `token` يُستخدم مرة واحدة، وصلاحيتها: نفاذ 5 دقايق، الدفع 48 ساعة، العقود 72 ساعة.
- رسالة الواتساب: الفرع، والنوع، والمبلغ، وزرار [موافق] [رفض] (لينك للـ API بالـ token).
- كل قرار يتسجل: مين، وإمتى، ومن أنهي قناة.
- الصلاحيات: مسؤول الفرع يوافق على نفاذ، والمالية تعتمد الدفع، ومدير المشتريات يعتمد العقود.

## 10. الأمان والامتثال

- مفيش كلمات سر في الكود. الـ Credentials في UiPath Orchestrator Assets، والـ API keys في `.env` أو Vault.
- الروبوت بيشتغل بحساب المنشأة الرسمي وبتفويضها، مش بحساب شخصي.
- `callback_token` مختلف لكل job، والـ API مايقبلش أي تحديث من غيره.
- البيانات مستضافة داخل السعودية (PDPL) في الاستخدام الحقيقي.
- مراجعة شروط استخدام البوابات مع القانونية قبل التشغيل.
- Login و RBAC للـ Dashboard والـ API **قبل أي تشغيل حقيقي**.

## 11. المراقبة

- Dashboard: عدد الـ jobs في كل حالة، ونسبة النجاح، ومتوسط مدة التجديد، والـ jobs المتعطلة.
- تنبيه لو روبوت فشل 3 مرات ورا بعض في نفس الخطوة، لأن ده غالبًا معناه إن واجهة البوابة اتغيرت.

## 12. مراحل التنفيذ

| المرحلة | المحتوى | معيار الانتهاء |
|---|---|---|
| **P1** | state machine + `job_events` + `approvals` + endpoints الروبوت + Kanban في الـ Dashboard. الروبوت **mock** (سكربت Python بيحاكي الحالات) | job يمشي من `queued` لـ `done` بالـ mock، و tests |
| **P2** | `orchestrator/client.py` + Queue حقيقية + تعديل Balady_License ليقرا من الـ Queue ويبلّغ الحالة | تجديد بلدي حقيقي واحد على فرع تجريبي |
| **P3** | موافقات واتساب (Meta Cloud API أو Unifonic) + الإيميل | موافقة نفاذ والدفع من الموبايل |
| **P4** | `CivilDefense_Renew` + اعتماد بلدي على الدفاع المدني | تجديد دفاع مدني حقيقي |
| **P5** | جدول `contracts` + `Contract_Renew` + Dynamics 365 | عقد صيانة يتجدد لحد PO |
| **P6** | Login/RBAC، و multi-tenant، والاستضافة | جاهز لعميل خارجي |
