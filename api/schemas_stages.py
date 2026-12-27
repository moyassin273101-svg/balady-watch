"""Stages of a staged renewal case (v5; docs/features/renewal-stages-design.md §2, §3).
Cases of v3/v4 have none: `stages`, `stage_total`, `stage` and `current_stage` are null."""
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .schemas_common import DbId, UtcDateTime

StageStatus = Literal["not_started", "running", "needs_human", "done_with_proof", "blocked",
                      "not_applicable"]
ProofKind = Literal[
    "masar_request_no", "masar_reply", "portal_request_no", "portal_screenshot",
    "nafath_reading", "lease_contract", "cd_certificate", "attach_confirmation",
    "fee_decision", "payment_receipt", "payment_status", "issued_status", "license_file",
    "new_expiry", "archive_record"]


class StageBrief(BaseModel):
    """A case's current stage (lists, the case header)."""
    no: int = Field(description="The stage's fixed number (1-12)")
    display_no: int = Field(description="The number shown: its rank among the stages of "
                                        "the case's template")
    key: str = Field(description="Stable id; address a stage by it, never by its index")
    name_ar: str
    status: StageStatus = Field(description="`not_applicable` is display only: the case "
                                            "ended before the stage (closure decision)")


class StageProof(BaseModel):
    kind: ProofKind
    label_ar: str
    state: Literal["present", "missing"]
    value: str | None = Field(description="A number, a date or a reading; null for a file")
    document_id: int | None = Field(description="The case document that proves it")
    robot_run_id: int | None = Field(description="The robot run that read or did it (its "
                                                 "steps carry the screenshots)")
    at: UtcDateTime | None
    by: str | None = Field(description="Display name of the person or the robot, never an "
                                       "email address")
    filename: str | None
    content_type: str | None
    reason: str | None = Field(description="A note that came with it (a reply's text, the "
                                           "reason of a decision)")


class StageDoneBy(BaseModel):
    kind: Literal["person", "robot", "system"]
    name: str = Field(description="Display name only")


class StageOut(StageBrief):
    proof: list[StageProof] = Field(description="One item per proof the stage needs; the "
                                                "stage is done only when none is missing")
    deadline_at: UtcDateTime | None = Field(description="The portal's document deadline "
                                                        "(not built yet: always null)")
    started_at: UtcDateTime | None
    finished_at: UtcDateTime | None = Field(description="Set once done with proof")
    due_at: UtcDateTime | None = Field(description="The open task's SLA due time")
    assignee: str | None = Field(description="Display name of who holds the open task")
    done_by: StageDoneBy | None


class PortalSubmissionIn(BaseModel):
    """Stage 3 by hand: the request a person submitted on Balady themselves."""
    model_config = ConfigDict(extra="forbid")
    portal_request_no: str = Field(min_length=1, max_length=64,
                                   pattern=r"^[A-Za-z0-9][A-Za-z0-9/_-]*$",
                                   description="The Balady request number")
    submitted_at: AwareDatetime = Field(description=(
        "When it was submitted: ISO 8601 with its offset; not in the future, not before "
        "the case opened (422)"))
    document_id: DbId = Field(description="A document of the same case, kind "
                                          "`portal_screenshot` (POST /documents)")
    note: str | None = Field(default=None, max_length=2000)
