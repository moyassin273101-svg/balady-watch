"""Request/response shapes of the human-task endpoints (P2.5, docs/API_CONTRACT_P2.md)."""
from typing import Literal

from pydantic import BaseModel, Field

from .schemas_common import DbId, UtcDateTime


class TaskComplete(BaseModel):
    note: str | None = Field(default=None, max_length=2000, description=(
        "Optional; mandatory (the reason) when closing a handed-off task"))
    evidence_file_id: DbId | None = Field(default=None, description=(
        "A document of the same case (POST /documents); required when the step "
        "requires_evidence"))
    outcome: str | None = Field(default=None, max_length=32, pattern=r"^[a-z_]+$",
                                description=(
        "One of the step's `outcomes` (TaskOut); required, with a note, when the step "
        "has outcomes, refused otherwise (422)"))


class TaskDecide(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=2000,
                             description="Required to reject (the reason)")


class TaskLinkResolve(BaseModel):
    token: str = Field(min_length=1, max_length=200,
                       description="The `token` query parameter of the email link")


class TaskLinkOut(BaseModel):
    task_id: int
    case_id: int


class DocumentOut(BaseModel):
    id: int
    case_id: int
    kind: str
    filename: str
    content_type: str
    size: int
    uploaded_at: UtcDateTime
