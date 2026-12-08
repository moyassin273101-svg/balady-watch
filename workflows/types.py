"""Workflow and activity payloads (Temporal's JSON converter handles dataclasses). Kept free
of database imports so the workflow sandbox can load them."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CaseInput:
    tenant_id: str
    case_id: int


@dataclass(frozen=True)
class CaseRun:
    """The workflow's single input (one dataclass: optional fields can be added later
    without breaking running workflows)."""
    tenant_id: str
    case_id: int
    poll_seconds: int = 3600
    check_queue: str | None = None   # agent checks' task queue; None = the workflow's

    @property
    def case(self) -> CaseInput:
        return CaseInput(self.tenant_id, self.case_id)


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
