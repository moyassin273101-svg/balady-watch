"""Pydantic response models for the API."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import UtcDateTime


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    city: str | None
    municipality: str | None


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


class AssetItem(BaseModel):
    id: int
    kind: str = Field(description="Asset kind key (GET /asset-kinds)")
    number: str | None
    branch_id: int
    branch_code: str
    branch_name: str
    region_code: str | None
    issue_date: date | None
    expiry_date: date
    days_left: int = Field(description="expiry_date - today; negative when expired")
    status: str
    open_case_id: int | None = Field(description="The asset's running case, if any")
    superseded_at: UtcDateTime | None = Field(
        default=None, description="Set on an archived version (include_archived=true)")
    superseded_by_id: int | None = Field(default=None, description="The version after it")
    status_reason: str | None = Field(default=None, description="Why suspended / cancelled")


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
    state: CaseState
    opened_at: UtcDateTime
    closed_at: UtcDateTime | None
    expiry_date: date
    days_left: int
    current_step: CurrentStep | None = Field(description="null when closed or cancelled")


class RobotRef(BaseModel):
    key: str
    display_name_ar: str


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


class CaseDocument(BaseModel):
    id: int
    kind: str | None
    filename: str
    uploaded_at: UtcDateTime
    uploaded_by: Person | None


class CaseDetail(CaseItem):
    timeline: list[TaskOut] = Field(description="Every template step in seq order")
    documents: list[CaseDocument]


class DashboardSummary(BaseModel):
    assets_total: int
    in_renewal_window: int = Field(description="Not expired, 90 days or fewer left")
    expired: int
    suspended: int = Field(default=0, description="Suspended by the authority")
    cancelled: int = Field(default=0, description="Cancelled by the authority")
    cases_active: int
    cases_by_state: dict[str, int]
    tasks_overdue: int
    tasks_waiting_human: int = Field(description="assigned, rejected or escalated")
    generated_at: UtcDateTime
