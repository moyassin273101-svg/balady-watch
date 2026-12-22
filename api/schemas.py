"""Pydantic response models for the API."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_assets import AssetItem, DashboardSummary  # noqa: F401 - re-exported
from .schemas_branches import BranchOut, BranchRegion  # noqa: F401 - re-exported
from .schemas_common import MasarCandidate, RobotRef, UtcDateTime  # noqa: F401 - re-exported


class LicenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    branch_code: str
    type: str
    number: str | None
    issue_date: date | None
    expiry_date: date
    status: str
    days_left: int


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_id: int
    level: str
    message: str
    created_at: UtcDateTime


class CheckResult(BaseModel):
    alerts: list[AlertOut]
    renewal_jobs_queued: int
    cases_opened: int = Field(description="Renewal cases opened by this check")


class RenewalJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_id: int
    branch_code: str
    license_type: str
    status: str
    created_at: UtcDateTime


class UploadResult(BaseModel):
    license: LicenseOut
    extracted: dict


class RegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class GrantOut(BaseModel):
    """A role held by a user, limited to the tenant (global), one region or one branch."""
    id: int
    role: str
    scope_type: Literal["global", "region", "branch"]
    scope_code: str | None
    orphaned: bool = Field(default=False, description=(
        "The region/branch no longer exists: the grant gives no access; revoke it"))


class MeOut(BaseModel):
    id: int
    email: str
    display_name: str | None
    tenant_id: str
    roles: list[GrantOut]
    permissions: list[str] = Field(description='"resource:action" strings, e.g. "assets:read"')


class RoleOut(BaseModel):
    key: str
    name: str
    permissions: list[str]


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str | None
    is_active: bool
    linked: bool = Field(description="True once the user has signed in with Keycloak")
    last_login_at: UtcDateTime | None
    roles: list[GrantOut]


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)


class GrantCreate(BaseModel):
    role: str = Field(max_length=64)
    scope_type: Literal["global", "region", "branch"] = "global"
    scope_code: str | None = Field(default=None, max_length=64,
                                   description="Region or branch code; empty for global")


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor: str
    action: str
    entity: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    at: UtcDateTime
    outcome: Literal["success", "denied", "failed"]
    request_id: str | None = Field(description="The X-Request-ID of the request that wrote "
                                   "the entry (null for the CLI and older entries)")


# --- P2 renewal cases (docs/API_CONTRACT_P2.md) ---------------------------------------

class AssetKindOut(BaseModel):
    key: str
    label_ar: str
    portal: str | None = Field(description="Portal Adapter key; null = tracked, no portal yet")
    template_kind: str | None = Field(description="Renewal template (cases open at 90 days)")
CaseState = Literal["open", "in_progress", "waiting_human", "escalated", "closed", "cancelled"]
TaskState = Literal["pending", "assigned", "submitted", "checking", "done", "rejected",
                    "escalated", "cancelled", "skipped"]
TimelineState = Literal["pending", "assigned", "submitted", "checking", "done", "rejected",
                        "escalated", "cancelled", "skipped", "upcoming"]
StepType = Literal["robot", "human", "approval", "agent_check"]


class Person(BaseModel):
    id: int
    name: str
    email: str


class CurrentStep(BaseModel):
    name: str
    type: StepType
    assignee: Person | None
    due_at: UtcDateTime | None
    overdue: bool


class CaseItem(BaseModel):
    id: int
    ref: str = Field(description='"BW-CASE-" + id zero-padded to 6 digits')
    asset_id: int
    asset_kind: str
    asset_number: str | None
    branch_id: int
    branch_code: str
    branch_name: str
    region_code: str | None
    template_id: int
    template_kind: str
    trigger: Literal["expiring", "suspended", "cancelled"] = Field(
        "expiring", description="The license situation that opened the case")
    state: CaseState
    opened_at: UtcDateTime
    closed_at: UtcDateTime | None
    expiry_date: date
    days_left: int
    current_step: CurrentStep | None = Field(description="null when closed or cancelled")
    outcome: str | None = Field(None, description=(
        "Set when a step's outcome ended the case (no renewed license expected)"))


class TaskOut(BaseModel):
    id: int | None = Field(description="null for upcoming timeline steps not reached yet")
    step_id: int
    seq: int
    step_name: str
    step_type: StepType
    requires_evidence: bool
    assignee: Person | None
    state: TimelineState
    assigned_at: UtcDateTime | None
    due_at: UtcDateTime | None
    completed_by: Person | None
    completed_at: UtcDateTime | None
    note: str | None
    evidence_file_id: int | None
    check_result: dict | None = Field(description="Last agent_check verdict: ok, reason, ...")
    return_reason: str | None
    attempts: int
    robot: RobotRef | None = Field(description="Robot behind the run button (P2.2)")
    can_run_robot: bool = Field(description="The caller may start the robot (P2.2)")
    outcomes: list[str] | None = Field(None, description=(
        "The outcomes this step is finished with (renewal v4 §b); null = no choice"))
    outcome: str | None = Field(None, description="The outcome the finished task reported")
    waiting_ar: str | None = Field(None, description=(
        "A Masar reply step still waiting: «في انتظار إفادة مسار منذ N أيام» (renewal v4 §e)"))
    waiting_for: Literal["masar_branch"] | None = Field(None, description=(
        "masar_branch: the Masar robot was unsure of the branch's name; confirm it with "
        "POST /tasks/{task_id}/masar-branch"))
    masar_branch_candidates: list[MasarCandidate] | None = Field(None, description=(
        "With waiting_for=masar_branch: the robot's candidates (may be empty)"))
    masar_request_open: bool | None = Field(None, description=(
        "On a Masar step: a Masar request is already open for the case; null elsewhere"))


class CaseDocument(BaseModel):
    id: int
    kind: str | None
    filename: str
    uploaded_at: UtcDateTime
    uploaded_by: Person | None


class CaseDetail(CaseItem):
    timeline: list[TaskOut] = Field(description="Every template step in seq order")
    documents: list[CaseDocument]
