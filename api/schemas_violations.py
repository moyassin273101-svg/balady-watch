"""Violations: the snapshot robot's request and verdicts, and the read API's models."""
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import UtcDateTime


class SnapshotIn(BaseModel):
    """Items are loose on purpose: each item is checked on its own (`invalid` or
    `needs_review`), so one bad row never refuses the page."""
    model_config = ConfigDict(extra="forbid")
    contract_version: str = Field(max_length=16)
    run_key: str = Field(min_length=1, max_length=64)
    robot_version: str | None = Field(None, max_length=64)
    items: list[Any] = Field(max_length=100, description="May be empty: a run "
                                        "that found no violation still counts as a run")


ViolationTrigger = Literal["unpaid_fine", "objection"]
AlertTopic = Literal["new", "deadline", "review", "unpaid_fine", "repeat"]
SnapshotVerdictName = Literal["created", "updated", "unchanged", "needs_review", "duplicate",
                              "invalid"]


class SnapshotVerdict(BaseModel):
    violation_no: str | None
    verdict: SnapshotVerdictName
    detail: str | None = None


class SnapshotOut(BaseModel):
    items: list[SnapshotVerdict]


class ViolationCaseAction(BaseModel):
    """One case button of a violation (or of its alert)."""
    trigger: ViolationTrigger
    label_ar: str
    can_open: bool = Field(description="Show the button: POST /violations/{id}/cases")
    running_case_id: int | None = Field(description="The case of this type already running")
    running_case_ref: str | None


class ViolationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    violation_no: str
    description: str | None
    detected_on: date | None
    license_no: str | None
    asset_id: int | None
    branch_id: int | None
    municipality: str | None
    regulation_item: str | None
    repeat_count: int | None
    units: int | None
    objection_deadline: date | None
    status: str | None
    fine_amount: Decimal | None
    invoice_status: str | None
    invoice_no: str | None = None
    cr_number: str | None = Field(None, description="The Commercial Register on the "
                                  "violation: a company may have several")
    establishment_name: str | None = None
    license_type: str | None = None
    notes: str | None = None
    raw_status: str | None = Field(None, description="The portal's own words for the status")
    needs_review: bool
    review_reason: str | None
    first_seen_at: UtcDateTime
    last_seen_at: UtcDateTime
    case_actions: list[ViolationCaseAction] = Field(
        default_factory=list, description="The cases the caller may open for it, and the "
                                          "running ones")


class ViolationAlertOut(BaseModel):
    id: int
    topic: AlertTopic
    level: str
    message: str
    created_at: UtcDateTime
    violation_id: int
    violation_no: str
    asset_id: int | None
    branch_id: int | None
    case_actions: list[ViolationCaseAction] = Field(
        description="unpaid_fine: pay the fine; deadline: object; repeat: both")


class ViolationCaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trigger: ViolationTrigger = Field(description="unpaid_fine: pay the fine (accountant); "
                                      "objection: object (licensing manager)")


class ViolationCaseOut(BaseModel):
    case_id: int
    ref: str
    trigger: ViolationTrigger


class ViolationSummary(BaseModel):
    open: int
    deadline_within_7_days: int
    open_fines_total: Decimal
    needs_review: int
    unpaid_fines: int = Field(0, description="Invoice unpaid and a fine above zero")
    unpaid_fines_total: Decimal = Decimal("0.00")
    repeated: int = Field(0, description="Repeat count of 2 or more")
    unlinked: int = Field(description="Not linked to a license (global scope only sees them)")
