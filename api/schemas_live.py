"""Response models of the P2.3 read API: agent steps, my tasks and the events of the case
stream (docs/API_CONTRACT_P2.md). The shared case/task/robot models are in api.schemas."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from .schemas import CaseState, CurrentStep, TaskOut, TaskState
from .schemas_robots import RobotRunStepOut

AgentDecision = Literal["approved", "rejected", "retry", "info", "handoff_human"]


class AgentStepOut(BaseModel):
    id: int
    at: datetime
    task_id: int | None
    tool: str = Field(description="Short display label of the tool the agent used")
    summary: str = Field(description="One or two Arabic lines, ready to display (a summary "
                                     "of the reason, not the model's raw reasoning)")
    decision: AgentDecision = Field(description="handoff_human: confidence was below "
                                                "AGENT_MIN_CONFIDENCE, a human task was made")
    confidence: float = Field(ge=0, le=1)


class MyTaskOut(TaskOut):
    id: int
    state: TaskState
    case_id: int
    case_ref: str
    branch_code: str
    branch_name: str
    asset_kind: str
    expiry_date: date
    days_left: int
    sla_ratio: float | None = Field(description="(now - assigned_at) / (due_at - assigned_at); "
                                                ">= 0.5 reminder, >= 1 overdue, >= 1.5 escalated")
    overdue: bool = Field(description="sla_ratio >= 1 and the task waits for the assignee")


class RobotStepEvent(BaseModel):
    """`robot_step` event of the case stream."""
    run_id: int
    step: RobotRunStepOut


class CaseStateEvent(BaseModel):
    """`case` event of the case stream."""
    id: int
    state: CaseState
    current_step: CurrentStep | None
