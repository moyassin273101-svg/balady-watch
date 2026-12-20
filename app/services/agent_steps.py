"""Agent Steps (DESIGN §2): one row per decision of the Renewal Agent, and the read model of
GET /cases/{id}/agent-steps (docs/API_CONTRACT_P2.md). The agent itself (agents/renewal/)
writes them through record_agent_step()."""
from collections.abc import Collection
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AGENT_DECISIONS, AgentStep
from app.services.cases import scoped_case
from app.services.events import emit
from app.tenancy import current_tenant
from app.timeutil import utc_now

# Tool key -> short Arabic label shown in the live panel. An unknown key is shown as it is.
TOOL_LABELS: dict[str, str] = {
    "read_asset": "قراءة بيانات الأصل",
    "read_documents": "قراءة المستندات",
    "check_dependencies": "فحص الاعتماديات",
    "request_robot_run": "طلب تشغيل روبوت",
    "create_human_task": "إنشاء مهمة بشرية",
    "verdict": "قرار التحقق",
    "human_decision": "قرار بشري",
    "robot_guard": "حارس الروبوت",
}


def step_item(step: AgentStep) -> dict[str, Any]:
    """The contract's agent-steps item. Inputs, outputs and traces are not served."""
    return {"id": step.id, "at": step.at, "task_id": step.task_id,
            "tool": TOOL_LABELS.get(step.tool, step.tool), "summary": step.summary_ar,
            "decision": step.decision, "confidence": step.confidence}


def record_agent_step(session: Session, tenant_id: str, case_id: int, *, tool: str,
                      summary_ar: str, decision: str, confidence: float,
                      task_id: int | None = None, input_json: dict[str, Any] | None = None,
                      output_json: dict[str, Any] | None = None, trace_id: str | None = None,
                      at: datetime | None = None, commit: bool = True) -> AgentStep:
    """Record one agent decision and queue it for the case's live stream.
    `summary_ar` is one or two display-ready Arabic lines, never raw model reasoning.
    Commits unless commit=False (the caller commits)."""
    if decision not in AGENT_DECISIONS:
        raise ValueError(f"unknown agent decision: {decision}")
    if not 0 <= confidence <= 1:
        raise ValueError(f"confidence must be between 0 and 1, got {confidence}")
    if not summary_ar.strip():
        raise ValueError("an agent step needs a summary")
    step = AgentStep(tenant_id=tenant_id, case_id=case_id, task_id=task_id, tool=tool,
                     summary_ar=summary_ar.strip(), decision=decision, confidence=confidence,
                     input_json=input_json, output_json=output_json, trace_id=trace_id,
                     at=at or utc_now())
    session.add(step)
    session.flush()
    emit(session, tenant_id, case_id, "agent_step", {"agent_step_id": step.id})
    if commit:
        session.commit()
    return step


def list_agent_steps(session: Session, case_id: int, branch_ids: Collection[int] | None,
                     limit: int = 50, offset: int = 0, tenant_id: str | None = None
                     ) -> tuple[list[dict[str, Any]], int] | None:
    """(page newest first, total), or None when the case is not in the tenant or outside
    branch_ids (None = every branch)."""
    tid = current_tenant(tenant_id)
    if scoped_case(session, tid, branch_ids, case_id) is None:
        return None
    where = (AgentStep.tenant_id == tid, AgentStep.case_id == case_id)
    total = session.scalar(select(func.count()).select_from(AgentStep).where(*where)) or 0
    rows = session.scalars(select(AgentStep).where(*where).order_by(AgentStep.id.desc())
                           .limit(limit).offset(offset)).all()
    return [step_item(s) for s in rows], total
