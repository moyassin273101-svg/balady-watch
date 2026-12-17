"""Schemas of license intake (docs/features/license-intake.md): the reviewed certificate
upload, a license's status and its documents."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import DbId, UtcDateTime

ManualStatus = Literal["active", "suspended", "cancelled"]
CaseAction = Literal["transfer", "cancel"]


class DraftFields(BaseModel):
    kind: str = Field(description="Asset kind key (GET /asset-kinds); `other` when unknown")
    number: str | None
    issue_date: date | None
    expiry_date: date | None
    uncertain_fields: list[Literal["kind", "number", "issue_date", "expiry_date"]] = Field(
        description="Fields the user should check: unclear, missing or low confidence")


class SupersedePreview(BaseModel):
    """The branch's current license of the same kind, which confirming would archive."""
    asset_id: int
    kind: str
    number: str | None
    expiry_date: date
    status: str
    open_case_id: int | None = Field(description="Its running renewal case, if any")
    case_rule: Literal["close", "ask"] | None = Field(
        description="With the extracted expiry date: `close` = the case is closed as "
                    "renewed (new expiry is later); `ask` = confirm needs `case_action`. "
                    "Recomputed at confirm from the confirmed expiry date")


class LicenseDraftOut(BaseModel):
    draft_id: int
    branch_code: str
    filename: str
    content_type: str
    size: int
    created_at: UtcDateTime
    expires_at: UtcDateTime
    extracted: DraftFields
    supersedes: SupersedePreview | None
    confirmed_at: UtcDateTime | None = Field(
        None, description="Set once the draft was confirmed; then `result` is what the "
                          "confirm answered and `supersedes` is null")
    result: "ConfirmResult | None" = None


class DraftConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(min_length=1, max_length=64)
    number: str | None = Field(default=None, max_length=64)
    issue_date: date | None = None
    expiry_date: date
    case_action: CaseAction | None = Field(
        default=None, description="Required only when the license being replaced has a "
                                  "running case and the new expiry date is not later")
    supersedes_asset_id: DbId | None = Field(
        default=None, description="Kind `other` only: the current document of this branch "
                                  "that the new one replaces. Omit it for a new document "
                                  "(nothing is archived). Other kinds replace the current "
                                  "license of the kind automatically and refuse this field")


class IntakeAsset(BaseModel):
    id: int
    kind: str
    number: str | None
    branch_id: int
    branch_code: str
    issue_date: date | None
    expiry_date: date
    days_left: int
    status: str


class ConfirmResult(BaseModel):
    asset: IntakeAsset
    superseded_asset_ids: list[int] = Field(description="Archived versions (never deleted)")
    document_id: int | None
    dependency_warnings: list[str] = Field(
        description="The Civil Defense rule for the branch's Balady license, re-evaluated "
                    "after this change (Arabic)")


class AssetStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ManualStatus
    reason: str | None = Field(default=None, max_length=500,
                               description="Required for suspended and cancelled")


class AssetStatusOut(BaseModel):
    id: int
    status: str
    status_reason: str | None
    opened_case_id: int | None = Field(
        default=None, description="The case this change opened (the admin's link for the "
                                  "situation), or null when none opened")


class PlannedStepOut(BaseModel):
    seq: int
    type: Literal["robot", "human", "approval", "agent_check"]
    label: str = Field(description="The step's Arabic name")
    robot_name: str | None = Field(description="The active robot that serves the step "
                                               "(Arabic name), or null")
    human_fallback: bool = Field(description="A robot step that no active robot serves: "
                                             "a person does it")


class RunningCaseOut(BaseModel):
    id: int
    template_label: str
    what_happens: str = Field(description="What the change does to this case (Arabic)")


class StatusPreviewOut(BaseModel):
    opens_case: bool
    template_key: str | None
    template_label: str | None
    steps: list[PlannedStepOut]
    running_case: RunningCaseOut | None
    note: str = Field(description="What happens, in one Arabic sentence")


class DocumentPerson(BaseModel):
    id: int
    name: str
    email: str


class AssetDocument(BaseModel):
    id: int
    kind: str
    filename: str
    content_type: str
    size: int
    uploaded_at: UtcDateTime
    uploaded_by: DocumentPerson | None
    asset_id: int
    case_id: int | None = Field(description="null for the license's own certificate")
    download_url: str = Field(description="Presigned link; stops working after expires_in")
    expires_in: int = Field(description="Seconds the link works")


LicenseDraftOut.model_rebuild()
