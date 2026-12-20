"""Balady (بلدي, municipal license): the first Portal Adapter (docs/ADDING_A_PORTAL.md).

Robot actions and steps follow docs/rpa/BALADY_ROBOT_CONTRACT.md.
"""
from app.portals.base import AccountSpec, ExtractionSpec, PortalAdapter, RobotSpec
from app.templates import CANCELLED, DAY, SUSPENDED, StepDef, TemplateDef

# DESIGN §3 "تجديد رخصة بلدي". Robot steps match docs/rpa/BALADY_ROBOT_CONTRACT.md actions.
# v3 (owner, 2026-12-17): the robot submits the renewal first. The old first two steps (the
# agent's requirements check and the officer's documents) are gone; the dependency rule
# (Civil Defense valid and not ending before Balady) is a guard before the submission robot
# runs (app/services/robot_guards.py, dependency_guard). Cases opened on v2 keep v2.
BALADY_RENEWAL = TemplateDef(
    kind="balady_renewal",
    asset_kind="balady",
    name="تجديد رخصة بلدي",
    version=3,
    steps=(
        StepDef(1, "submit_renewal", "الدخول وتقديم طلب التجديد", "robot", sla_minutes=DAY),
        # The account's Nafath owner (nafath_step below); this role is the fallback.
        StepDef(2, "nafath_approval", "موافقة نفاذ", "human",
                default_role="licensing_manager", sla_minutes=5),
        StepDef(3, "approve_fees", "اعتماد الرسوم", "approval",
                default_role="finance_approver", sla_minutes=2 * DAY),
        StepDef(4, "pay_sadad", "السداد عبر سداد", "human", default_role="accountant",
                sla_minutes=2 * DAY, requires_evidence=True),
        StepDef(5, "verify_payment", "التحقق من السداد على البوابة", "agent_check",
                sla_minutes=DAY, check_strategy="robot_verify_payment"),
        StepDef(6, "track_request", "متابعة الطلب يوميًا حتى الإصدار", "robot"),
        StepDef(7, "download_license", "تنزيل الرخصة الجديدة وتحديث تاريخ الانتهاء", "robot",
                check_strategy="license_llm"),
        StepDef(8, "close_case", "إغلاق الحالة وأرشفة المستندات", "agent_check",
                check_strategy="close"),
    ),
)

# The other situations of a Balady license (owner, 2026-12-14). One robot step named after
# its contract action, then a person's step: with no robot linked (or a disabled one) the
# robot step is skipped with a note and the person does the work.
BALADY_SUSPENSION_LIFT = TemplateDef(
    kind="balady_suspension_lift", asset_kind="balady", name="رفع إيقاف رخصة بلدي",
    version=1, trigger=SUSPENDED,
    steps=(
        StepDef(1, "lift_suspension", "تقديم طلب رفع الإيقاف على البوابة", "robot",
                sla_minutes=DAY),
        StepDef(2, "confirm_lift", "متابعة رفع الإيقاف وإرفاق ما يثبته", "human",
                default_role="licensing_manager", sla_minutes=3 * DAY,
                requires_evidence=True),
    ),
)
BALADY_REISSUE = TemplateDef(
    kind="balady_reissue", asset_kind="balady", name="إعادة إصدار رخصة بلدي",
    version=1, trigger=CANCELLED,
    steps=(
        StepDef(1, "reissue_license", "تقديم طلب إعادة الإصدار على البوابة", "robot",
                sla_minutes=DAY),
        StepDef(2, "confirm_reissue", "متابعة إعادة الإصدار وإرفاق ما يثبتها", "human",
                default_role="licensing_manager", sla_minutes=5 * DAY,
                requires_evidence=True),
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
    situation_templates=(BALADY_SUSPENSION_LIFT, BALADY_REISSUE),
)
