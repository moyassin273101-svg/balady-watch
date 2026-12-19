"""The Balady renewal template v2 (before the owner's 2026-12-17 change: the agent's
requirements check and the officer's documents came before the robot's submission).

Cases opened on v2 keep running on it after v3, so the engine must still handle it: tests of
the mechanics that live on those steps (agent checks, a person's submission, the documents
step) run on v2 through the `renewal_v2` fixture (tests/conftest.py), which registers the
Balady adapter with this template (app.portals.registry.register). Not a test module."""
from dataclasses import replace

from app.portals.adapters.balady import ADAPTER
from app.portals.base import PortalAdapter
from app.templates import DAY, StepDef, TemplateDef

BALADY_RENEWAL_V2 = TemplateDef(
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


def v2_adapter() -> PortalAdapter:
    """The Balady adapter as it was with the v2 renewal template."""
    return replace(ADAPTER, template=BALADY_RENEWAL_V2)
