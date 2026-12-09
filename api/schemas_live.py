"""Response models of the P2.3 read API: agent steps, my tasks and the events of the case
stream (docs/API_CONTRACT_P2.md). The shared case/task/robot models are in api.schemas."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .schemas import CaseState, CurrentStep, TaskOut, TaskState
from .schemas_common import UtcDateTime
from .schemas_robots import RobotRunItem, RobotRunStepOut

AgentDecision = Literal["approved", "rejected", "retry", "info", "handoff_human"]


class AgentStepOut(BaseModel):
    id: int
    at: UtcDateTime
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
    sla_stage: int | None = Field(ge=0, le=3, description=(
        "SLA stage of sla_ratio (app/services/sla.py STAGES): 0 none yet, 1 reminder "
        "(>= 0.5), 2 overdue (>= 1), 3 escalated (>= 1.5); null without an SLA"))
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


# --- The case stream as OpenAPI schemas ------------------------------------------------
# One SSE message = `id:` + `event:` + `data:` (JSON). These models describe the three
# fields together so that web/ can generate its types; nothing is sent in this envelope.


class AgentStepStreamEvent(BaseModel):
    id: int = Field(description="case_events.id, the SSE id (Last-Event-ID)")
    event: Literal["agent_step"]
    data: AgentStepOut


class RobotStepStreamEvent(BaseModel):
    id: int
    event: Literal["robot_step"]
    data: RobotStepEvent


class RobotRunStreamEvent(BaseModel):
    id: int
    event: Literal["robot_run"]
    data: RobotRunItem


class TaskStreamEvent(BaseModel):
    id: int
    event: Literal["task"]
    data: TaskOut


class CaseStreamStateEvent(BaseModel):
    id: int
    event: Literal["case"]
    data: CaseStateEvent


CaseStreamEvent = Annotated[
    AgentStepStreamEvent | RobotStepStreamEvent | RobotRunStreamEvent | TaskStreamEvent
    | CaseStreamStateEvent, Field(discriminator="event")]
