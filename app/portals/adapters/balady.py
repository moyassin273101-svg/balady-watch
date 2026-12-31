"""Balady (بلدي, municipal license): the first Portal Adapter (docs/ADDING_A_PORTAL.md).

Robot actions and steps follow docs/rpa/BALADY_ROBOT_CONTRACT.md.
"""
from dataclasses import replace

from app.portals.base import AccountSpec, ExtractionSpec, PortalAdapter, RobotSpec
from app.templates import (
    CANCELLED,
    DAY,
    END,
    OBJECTION,
    SUSPENDED,
    UNPAID_FINE,
    StageDef,
    StepDef,
    TemplateDef,
)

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

# v4 (docs/features/renewal-v4-design.md §a, owner 2026-12-20): the Masar eviction clearance
# first. Batch robots open the request and read the evictions officer's reply; no closure
# goes on with v3's steps unchanged (renumbered), a closure goes to the licensing manager,
# who transfers or cancels the license and the case ends. Only tenants switched to v4
# (app.services.renewal_version) open v4 cases; v3 stays the default.
MASAR_REQUEST, MASAR_REPLY, CLOSURE_DECISION = (
    "masar_clearance_request", "masar_clearance_reply", "closure_decision")
BALADY_RENEWAL_V4 = TemplateDef(
    kind="balady_renewal",
    asset_kind="balady",
    name="تجديد رخصة بلدي (مع إفادة الإخلاء من مسار)",
    version=4,
    steps=(
        StepDef(1, MASAR_REQUEST, "فتح طلب إفادة الإخلاء في مسار", "robot", sla_minutes=DAY),
        StepDef(2, MASAR_REPLY, "انتظار إفادة الإخلاء", "robot",
                outcomes=("no_closure", "closure"),
                next_by_outcome=(("no_closure", "submit_renewal"),
                                 ("closure", CLOSURE_DECISION))),
        StepDef(3, CLOSURE_DECISION, "قرار الإغلاق: نقل الرخصة أو إلغاؤها", "human",
                default_role="licensing_manager", sla_minutes=2 * DAY,
                outcomes=("transfer", "cancel"),
                next_by_outcome=(("transfer", END), ("cancel", END))),
        *(replace(s, seq=s.seq + 3) for s in BALADY_RENEWAL.steps),
    ),
)

# v5 (docs/features/renewal-stages-design.md, owner 2026-12-23): the renewal as 12 fixed
# stages, each finished only with its proof. v4's steps with their stage and proof, plus
# the robot's reading of the Nafath approval (stage 4), the two documents (stage 5) and
# their attachment on Balady (stage 6). The closure decision has no stage: it ends the case.
# Stage 5 is a person's step until the upload links exist (design §5, a later PR).
NAFATH_VERIFY, REQUEST_DOCUMENTS, ATTACH_DOCUMENTS = (
    "nafath_verify", "request_documents", "attach_documents")
BALADY_STAGES = (
    StageDef(1, "masar_request", "طلب إخلاء الطرف من مسار"),
    StageDef(2, "masar_reply", "رد مسار"),
    StageDef(3, "submit", "تقديم طلب التجديد في بلدي"),
    StageDef(4, "nafath", "موافقة نفاذ"),
    StageDef(5, "documents", "طلب المستندات"),
    StageDef(6, "attach", "إرفاق المستندات في بلدي"),
    StageDef(7, "fees", "اعتماد الرسوم"),
    StageDef(8, "payment", "السداد عبر سداد"),
    StageDef(9, "payment_check", "التحقق من السداد"),
    StageDef(10, "tracking", "متابعة حتى الإصدار"),
    StageDef(11, "license", "تنزيل الرخصة وتحديث الانتهاء"),
    StageDef(12, "archive", "الإغلاق والأرشفة"),
)
_V4 = {s.key: s for s in BALADY_RENEWAL_V4.steps}
BALADY_RENEWAL_V5 = TemplateDef(
    kind="balady_renewal",
    asset_kind="balady",
    name="تجديد رخصة بلدي (مراحل ثابتة بإثبات)",
    version=5,
    stages=BALADY_STAGES,
    switch_robot_steps=("submit_renewal",),
    steps=(
        replace(_V4[MASAR_REQUEST], stage=1, proof=("masar_request_no",)),
        replace(_V4[MASAR_REPLY], stage=2, proof=("masar_reply",)),
        _V4[CLOSURE_DECISION],
        replace(_V4["submit_renewal"], stage=3,
                proof=("portal_request_no", "portal_screenshot")),
        replace(_V4["nafath_approval"], stage=4),
        StepDef(6, NAFATH_VERIFY, "تحقق الروبوت من موافقة نفاذ في بلدي", "agent_check",
                sla_minutes=DAY, check_strategy="robot_read_nafath", stage=4,
                proof=("nafath_reading",)),
        StepDef(7, REQUEST_DOCUMENTS, "طلب المستندات: عقد الإيجار وشهادة الدفاع المدني",
                "human", default_role="licensing_manager", sla_minutes=5 * DAY, stage=5,
                proof=("lease_contract", "cd_certificate")),
        StepDef(8, ATTACH_DOCUMENTS, "إرفاق المستندات في بلدي", "robot", sla_minutes=DAY,
                stage=6, proof=("attach_confirmation",)),
        replace(_V4["approve_fees"], seq=9, stage=7, proof=("fee_decision",)),
        replace(_V4["pay_sadad"], seq=10, stage=8, proof=("payment_receipt",)),
        replace(_V4["verify_payment"], seq=11, stage=9, proof=("payment_status",)),
        replace(_V4["track_request"], seq=12, stage=10, proof=("issued_status",)),
        replace(_V4["download_license"], seq=13, stage=11,
                proof=("license_file", "new_expiry")),
        replace(_V4["close_case"], seq=14, stage=12, proof=("archive_record",)),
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
# A violation of the license (owner, 2026-12-31): one person's step with its evidence, opened
# with a button. The objection is due by the violation's own deadline when that comes first
# (app/services/violation_cases.py).
BALADY_PAY_FINE = TemplateDef(
    kind="balady_pay_fine", asset_kind="balady", name="سداد غرامة مخالفة بلدية",
    version=1, trigger=UNPAID_FINE,
    steps=(StepDef(1, "pay_fine", "سداد غرامة المخالفة وإرفاق إيصال السداد", "human",
                   default_role="accountant", sla_minutes=5 * DAY, requires_evidence=True),),
)
BALADY_FILE_OBJECTION = TemplateDef(
    kind="balady_file_objection", asset_kind="balady", name="الاعتراض على مخالفة بلدية",
    version=1, trigger=OBJECTION,
    steps=(StepDef(1, "file_objection", "تقديم الاعتراض على المخالفة وإرفاق ما يثبته", "human",
                   default_role="licensing_manager", sla_minutes=3 * DAY,
                   requires_evidence=True),),
)
PROCESS = "Balady_License"
MASAR_PROCESS = "Masar_Clearance"

ADAPTER = PortalAdapter(
    key="balady",
    name_ar="بوابة بلدي",
    asset_kind="balady",
    asset_label_ar="بلدي",
    template=BALADY_RENEWAL,
    template_versions=(BALADY_RENEWAL_V4, BALADY_RENEWAL_V5),
    account=AccountSpec(key="balady_main", name_ar="حساب بلدي الرئيسي",
                        credential_asset="BW_Portal_balady_main"),
    # Masar (Microsoft account, §j.3): never created by setup; the admin adds it before v4.
    extra_accounts=(AccountSpec(key="masar_main", name_ar="حساب مسار",
                                credential_asset="BW_Portal_masar_main", portal="masar"),),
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
        RobotSpec("masar_open_request", "روبوت فتح طلب إفادة الإخلاء", "masar_open_request",
                  MASAR_REQUEST, MASAR_PROCESS, account_key="masar_main", mode="batch"),
        RobotSpec("masar_read_reply", "روبوت قراءة إفادة الإخلاء", "masar_read_reply",
                  MASAR_REPLY, MASAR_PROCESS, account_key="masar_main", mode="batch"),
        # v5: in the contract, no UiPath process implements them yet (seeded inactive).
        RobotSpec("balady_read_nafath", "روبوت قراءة موافقة نفاذ", "read_nafath_status",
                  NAFATH_VERIFY, PROCESS, seed_active=False),
        RobotSpec("balady_attach_documents", "روبوت إرفاق المستندات", "attach_documents",
                  ATTACH_DOCUMENTS, PROCESS, seed_active=False),
    ),
    extraction=ExtractionSpec(
        document_name_ar="رخصة بلدية (رخصة نشاط تجاري من الأمانة/البلدية)",
        hints_ar=("عليها شعار وزارة الشؤون البلدية والقروية والإسكان أو اسم الأمانة،",
                  "ورقم الرخصة هو \"رقم الرخصة\" وليس رقم السجل التجاري."),
        import_aliases=("بلدي", "رخصة بلدي", "رخصة بلدية"),
    ),
    nafath_step="nafath_approval",
    situation_templates=(BALADY_SUSPENSION_LIFT, BALADY_REISSUE, BALADY_PAY_FINE,
                         BALADY_FILE_OBJECTION),
)
