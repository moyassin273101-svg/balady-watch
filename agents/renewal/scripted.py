"""A deterministic model for the Renewal Agent (AGENT_MODEL=scripted): demo, demo seed and
end-to-end tests, never production (agents/renewal/llm.py refuses it there).

It is a Pydantic AI FunctionModel, so the agent around it is the real one: the same five
tools (each recorded as an agent step), the same runner rules (dependency rules first, the
confidence threshold, hand-offs). Only the choice of tools and the verdict are scripted, by
the step's check strategy and what the tools returned."""
import json
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

CONFIDENT = 0.95

# check strategy (or the robot action of a robot step) -> the tools to call, in order
PLANS: dict[str, tuple[str, ...]] = {
    "dependencies": ("read_asset", "check_dependencies"),
    "document_llm": ("read_documents",),
    "license_llm": ("read_documents",),
    "close": ("read_documents",),
}


def _facts(messages: list[ModelMessage]) -> dict[str, Any]:
    for message in messages:
        for part in getattr(message, "parts", ()):
            if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                return json.loads(part.content)
    return {}


def _returns(messages: list[ModelMessage]) -> dict[str, Any]:
    return {part.tool_name: part.content for message in messages
            if isinstance(message, ModelRequest) for part in message.parts
            if isinstance(part, ToolReturnPart)}


def _plan(facts: dict[str, Any]) -> tuple[str, ...]:
    strategy = facts["step"].get("check_strategy") or ""
    if strategy.startswith("robot_"):
        run = facts.get("latest_robot_run") or {}
        return () if run.get("status") == "done" else ("request_robot_run",)
    return PLANS.get(strategy, ())


def _verdict(decision: str, summary: str, confidence: float = CONFIDENT) -> dict[str, Any]:
    return {"decision": decision, "summary_ar": summary, "confidence": confidence}


def _documents(facts: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    docs = (found.get("read_documents") or {}).get("documents") or []
    strategy = facts["step"]["check_strategy"]
    if strategy == "document_llm":
        if any(d["is_task_evidence"] for d in docs):
            return _verdict("approved", "المستند المطلوب مرفق بالمهمة ويخص هذه الحالة.")
        return _verdict("rejected", "لا يوجد مستند مرفق بالمهمة؛ يجب إرفاق المستند المطلوب.")
    if any(d["from_robot"] and d["kind"] == "license_pdf" for d in docs):
        if strategy == "close":
            return _verdict("approved", "الرخصة الجديدة محفوظة في مستندات الحالة؛ يمكن إغلاقها.")
        return _robot(facts)
    return _verdict("rejected", "لم يُعثر على ملف الرخصة الجديدة في مستندات الحالة.")


def _robot(facts: dict[str, Any]) -> dict[str, Any]:
    """Judge the latest robot run of the step by its action's result."""
    run = facts.get("latest_robot_run") or {}
    result = run.get("result") or {}
    if run.get("status") != "done":
        return _verdict("rejected", "لم ينته تشغيل الروبوت بنجاح؛ تلزم مراجعة.")
    action = run.get("action")
    if action == "submit_renewal" and result.get("request_number"):
        return _verdict("approved", f"قُدِّم طلب التجديد برقم {result['request_number']}، "
                                    f"والرسوم {result.get('fee_amount') or '—'} ريال.")
    if action == "verify_payment" and result.get("paid") == "true":
        return _verdict("approved", f"تأكد السداد على البوابة للفاتورة "
                                    f"{result.get('sadad_bill_number') or '—'}.")
    if action == "check_status" and result.get("status") == "issued":
        return _verdict("approved", "صدرت الرخصة المجددة على البوابة.")
    if action == "download_license" and result.get("new_expiry_date"):
        return _verdict("approved", f"نُزِّلت الرخصة الجديدة، وتاريخ انتهائها "
                                    f"{result['new_expiry_date']}.")
    if action == "read_nafath_status" and result.get("approved") == "true":
        return _verdict("approved", "قرأ الروبوت موافقة نفاذ على الطلب في بلدي.")
    if action == "attach_documents":
        return _verdict("approved", "أرفق الروبوت المستندات بالطلب في بلدي.")
    return _verdict("rejected", f"نتيجة الروبوت لا تؤكد إتمام الخطوة ({action}).")


def _conclude(facts: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    strategy = facts["step"].get("check_strategy") or ""
    if strategy == "dependencies":
        issues = (found.get("check_dependencies") or {}).get("issues") or []
        if issues:
            return _verdict("rejected", "؛ ".join(issues))
        return _verdict("approved", "الاعتماديات سليمة: الشهادات المطلوبة سارية.")
    if "request_robot_run" in found:
        return _verdict("retry", "طُلب تشغيل الروبوت للتحقق، وتُستكمل الخطوة بعد نتيجته.")
    if strategy in PLANS:
        return _documents(facts, found)
    return _robot(facts)


def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    facts, found = _facts(messages), _returns(messages)
    pending = [name for name in _plan(facts) if name not in found]
    if pending:
        return ModelResponse(parts=[ToolCallPart(pending[0], {})])
    verdict = _conclude(facts, found)
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, verdict)])


def scripted_model() -> FunctionModel:
    return FunctionModel(respond, model_name="scripted")
