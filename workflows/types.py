"""Workflow and activity payloads (Temporal's JSON converter handles dataclasses). Kept free
of database imports so the workflow sandbox can load them."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CaseInput:
    tenant_id: str
    case_id: int


@dataclass(frozen=True)
class CheckInput:
    tenant_id: str
    task_id: int


@dataclass(frozen=True)
class StepResult:
    """app.services.engine.Next across the activity boundary."""
    action: str                      # "check" | "wait" | "closed"
    task_id: int | None = None
    wait_seconds: int | None = None


def workflow_id(tenant_id: str, case_id: int) -> str:
    """One workflow per case; the id is stored in cases.temporal_workflow_id."""
    return f"case-{tenant_id}-{case_id}"
