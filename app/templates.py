"""Renewal workflow templates defined in code (DESIGN §2, §3).

Each template is a plain list of steps whose fields are exactly the `template_steps`
columns, so the list can move to admin-edited rows later without a rewrite. Until then
app.services.templates.ensure_templates() writes these lists into the tables (the cases
and the API read the rows, never these constants directly).
"""
from dataclasses import dataclass

DAY = 24 * 60  # minutes


@dataclass(frozen=True)
class StepDef:
    seq: int
    key: str
    name: str                      # Arabic label
    type: str                      # robot | human | approval | agent_check
    default_role: str | None = None
    sla_minutes: int | None = None
    requires_evidence: bool = False
    check_strategy: str | None = None


@dataclass(frozen=True)
class TemplateDef:
    kind: str
    asset_kind: str
    name: str
    version: int
    steps: tuple[StepDef, ...]


# DESIGN §3 "تجديد رخصة بلدي". Robot steps match docs/rpa/BALADY_ROBOT_CONTRACT.md actions.
BALADY_RENEWAL = TemplateDef(
    kind="balady_renewal",
    asset_kind="balady",
    name="تجديد رخصة بلدي",
    version=1,
    steps=(
        StepDef(1, "check_requirements", "فحص المتطلبات (إيجار، دفاع مدني، سجل)",
                "agent_check", check_strategy="dependencies"),
        StepDef(2, "complete_documents", "استكمال المستندات الناقصة", "human",
                default_role="branch_officer", sla_minutes=5 * DAY, requires_evidence=True,
                check_strategy="document_llm"),
        StepDef(3, "submit_renewal", "الدخول وتقديم طلب التجديد", "robot", sla_minutes=DAY),
        # Assigned to the portal account's Nafath owner (P2.2); this role is the fallback.
        StepDef(4, "nafath_approval", "موافقة نفاذ", "human",
                default_role="licensing_manager", sla_minutes=5),
        StepDef(5, "approve_fees", "اعتماد الرسوم", "approval",
                default_role="finance_approver", sla_minutes=2 * DAY),
        StepDef(6, "pay_sadad", "السداد عبر سداد", "human", default_role="accountant",
                sla_minutes=2 * DAY, requires_evidence=True),
        StepDef(7, "verify_payment", "التحقق من السداد على البوابة", "agent_check",
                sla_minutes=DAY, check_strategy="robot_verify_payment"),
        StepDef(8, "track_request", "متابعة الطلب يوميًا لحد الإصدار", "robot"),
        StepDef(9, "download_license", "تنزيل الرخصة الجديدة وتحديث تاريخ الانتهاء", "robot",
                check_strategy="license_llm"),
        StepDef(10, "close_case", "إغلاق الحالة وأرشفة المستندات", "agent_check",
                check_strategy="close"),
    ),
)

TEMPLATES: tuple[TemplateDef, ...] = (BALADY_RENEWAL,)

# A case opens when an asset of a kind with a template has this many days left or fewer.
RENEWAL_WINDOW_DAYS = 90
