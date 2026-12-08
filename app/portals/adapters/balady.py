"""Balady (بلدي, municipal license): the first Portal Adapter (docs/ADDING_A_PORTAL.md).

Robot actions and steps follow docs/rpa/BALADY_ROBOT_CONTRACT.md.
"""
from app.portals.base import AccountSpec, ExtractionSpec, PortalAdapter, RobotSpec
from app.templates import DAY, StepDef, TemplateDef

# DESIGN §3 "تجديد رخصة بلدي". Robot steps match docs/rpa/BALADY_ROBOT_CONTRACT.md actions.
BALADY_RENEWAL = TemplateDef(
    kind="balady_renewal",
    asset_kind="balady",
    name="تجديد رخصة بلدي",
    version=2,  # v2: step 8 name in standard Arabic
    steps=(
        StepDef(1, "check_requirements", "فحص المتطلبات (إيجار، دفاع مدني، سجل)",
                "agent_check", check_strategy="dependencies"),
        StepDef(2, "complete_documents", "استكمال المستندات الناقصة", "human",
                default_role="branch_officer", sla_minutes=5 * DAY, requires_evidence=True,
                check_strategy="document_llm"),
        StepDef(3, "submit_renewal", "الدخول وتقديم طلب التجديد", "robot", sla_minutes=DAY),
        # The account's Nafath owner (nafath_step below); this role is the fallback.
        StepDef(4, "nafath_approval", "موافقة نفاذ", "human",
                default_role="licensing_manager", sla_minutes=5),
        StepDef(5, "approve_fees", "اعتماد الرسوم", "approval",
                default_role="finance_approver", sla_minutes=2 * DAY),
        StepDef(6, "pay_sadad", "السداد عبر سداد", "human", default_role="accountant",
                sla_minutes=2 * DAY, requires_evidence=True),
        StepDef(7, "verify_payment", "التحقق من السداد على البوابة", "agent_check",
                sla_minutes=DAY, check_strategy="robot_verify_payment"),
        StepDef(8, "track_request", "متابعة الطلب يوميًا حتى الإصدار", "robot"),
        StepDef(9, "download_license", "تنزيل الرخصة الجديدة وتحديث تاريخ الانتهاء", "robot",
                check_strategy="license_llm"),
        StepDef(10, "close_case", "إغلاق الحالة وأرشفة المستندات", "agent_check",
                check_strategy="close"),
    ),
)

PROCESS = "Balady_License"

ADAPTER = PortalAdapter(
    key="balady",
    name_ar="بوابة بلدي",
    asset_kind="balady",
    asset_label_ar="بلدي",
    template=BALADY_RENEWAL,
    account=AccountSpec(key="balady_main", name_ar="حساب بلدي الرئيسي",
                        credential_asset="BW_Portal_balady_main"),
    # verify_payment serves an agent_check step: the agent starts it (P2.3); the others back
    # the "تشغيل الروبوت" button.
    robots=(
        RobotSpec("balady_submit_renewal", "روبوت تقديم طلب التجديد", "submit_renewal",
                  "submit_renewal", PROCESS),
        RobotSpec("balady_verify_payment", "روبوت التحقق من السداد", "verify_payment",
                  "verify_payment", PROCESS),
        RobotSpec("balady_check_status", "روبوت متابعة الطلب", "check_status",
                  "track_request", PROCESS),
        RobotSpec("balady_download_license", "روبوت تنزيل الرخصة", "download_license",
                  "download_license", PROCESS),
    ),
    extraction=ExtractionSpec(
        document_name_ar="رخصة بلدية (رخصة نشاط تجاري من الأمانة/البلدية)",
        hints_ar=("عليها شعار وزارة الشؤون البلدية والقروية والإسكان أو اسم الأمانة،",
                  "ورقم الرخصة هو \"رقم الرخصة\" وليس رقم السجل التجاري."),
        import_aliases=("بلدي", "رخصة بلدي", "رخصة بلدية"),
    ),
    nafath_step="nafath_approval",
)
