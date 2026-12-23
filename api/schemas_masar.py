"""Request and response models of the batch robots' work and results
(/rpa/batch/{action}/work, /results; docs/rpa/MASAR_ROBOT_CONTRACT.md). Field limits here
are loose on purpose: the per-item rules give an `invalid` verdict to one item instead of
refusing the whole batch."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import UtcDateTime


class BatchWorkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(50, ge=1, le=200)
    request_key: str | None = Field(None, min_length=1, max_length=64,
                                    description="The robot's run id: a retry within the "
                                                "lease returns the same claim")


class BatchItem(BaseModel):
    work_id: int
    branch_name: str
    branch_code: str
    license_number: str | None
    civil_defense_permit_no: str | None
    expiry_date: date
    masar_branch_name: str | None
    masar_request_no: str | None
    attempt: int


class BatchWorkOut(BaseModel):
    claim_id: str | None = Field(description="null when there is no work")
    claimed_until: UtcDateTime | None
    contract_version: str
    items: list[BatchItem]


class Candidate(BaseModel):
    name: str | None = Field(None, max_length=400)
    score: float | None = None


class BatchResultItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    work_id: int | None = None
    status: str = Field(max_length=16)
    masar_request_no: str | None = Field(None, max_length=128)
    masar_branch_name: str | None = Field(None, max_length=400)
    match_score: float | None = Field(None, description="0-1; checked per item (`invalid`)")
    candidates: list[Candidate] | None = Field(None, max_length=10)
    error_code: str | None = Field(None, max_length=64)
    error_message: str | None = Field(None, max_length=2000)
    closure: str | None = Field(None, max_length=8)
    reply_text: str | None = Field(None, max_length=4000)
    replied_at: str | None = Field(None, max_length=64)


class BatchResultsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str = Field(min_length=1, max_length=40)
    contract_version: str = Field(max_length=16)
    robot_version: str | None = Field(None, max_length=64)
    items: list[BatchResultItem] = Field(min_length=1, max_length=100)


Verdict = Literal["recorded", "acknowledged", "already_recorded", "conflict", "case_closed",
                  "unknown", "invalid"]


class BatchVerdict(BaseModel):
    work_id: int | None
    masar_request_no: str | None
    verdict: Verdict
    detail: str | None = None


class BatchResultsOut(BaseModel):
    items: list[BatchVerdict]
