"""Pydantic response models for the API."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
    created_at: datetime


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
    created_at: datetime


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
    last_login_at: datetime | None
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
    at: datetime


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


class CurrentStep(BaseModel):
    name: str
    type: StepType
    assignee: Person | None
    due_at: datetime | None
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
    opened_at: datetime
    closed_at: datetime | None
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
    assigned_at: datetime | None
    due_at: datetime | None
    completed_by: Person | None
    completed_at: datetime | None
    note: str | None
    evidence_file_id: int | None
    check_result: dict | None = Field(description="Last agent_check verdict: ok, reason, ...")
    return_reason: str | None
    attempts: int
    robot: RobotRef | None = Field(description="Robot behind the run button (P2.2)")
    can_run_robot: bool = Field(description="The caller may start the robot (P2.2)")


AgentDecision = Literal["approved", "rejected", "retry", "info", "handoff_human"]


class AgentStepOut(BaseModel):
    id: int
    at: datetime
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
    overdue: bool = Field(description="sla_ratio >= 1 and the task waits for the assignee")


class CaseDocument(BaseModel):
    id: int
    kind: str | None
    filename: str
    uploaded_at: datetime
    uploaded_by: Person | None


class CaseDetail(CaseItem):
    timeline: list[TaskOut] = Field(description="Every template step in seq order")
    documents: list[CaseDocument]


class DashboardSummary(BaseModel):
    assets_total: int
    in_renewal_window: int = Field(description="Not expired, 90 days or fewer left")
    expired: int
    cases_active: int
    cases_by_state: dict[str, int]
    tasks_overdue: int
    tasks_waiting_human: int = Field(description="assigned, rejected or escalated")
    generated_at: datetime


# --- P2.2 robot runs (docs/API_CONTRACT_P2.md "Endpoints — robot runs") -----------------

RobotRunStatus = Literal["queued", "ready", "running", "done", "failed", "expired",
                         "cancelled"]
RobotStepStatus = Literal["queued", "running", "success", "failed"]


class RobotLaunch(BaseModel):
    provider: Literal["uipath", "mock"]
    mode: Literal["attended", "unattended"]
    process_name: str
    launch_token: str = Field(description="For the pagehide beacon (POST /robot-runs/{id}/"
                                          "abandon); valid for this run only")
    heartbeat_seconds: int = Field(description="Send POST /robot-runs/{id}/heartbeat this "
                                               "often while the run is active")
    input_arguments: dict[str, str] = Field(description='{"in_BW_Input": "<JSON string, '
                                                        'robot contract §3>"}')


class RobotRunStarted(BaseModel):
    run_id: int
    status: Literal["ready", "queued"]
    queue_position: int | None
    start_before: datetime | None
    launch: RobotLaunch | None = Field(description="null while queued")


class RobotRunStepOut(BaseModel):
    seq: int
    name: str
    status: RobotStepStatus
    message: str | None
    at: datetime
    screenshot_url: str | None = Field(description="Pre-signed GET URL, 15 minutes")


class RobotRunItem(BaseModel):
    id: int
    task_id: int | None = Field(description="null outside the caller's branch scope")
    case_id: int | None
    case_ref: str | None
    branch_code: str | None
    robot: RobotRef
    action: str
    mode: Literal["attended", "unattended"]
    provider: Literal["uipath", "mock"]
    portal_account: str
    requested_by: Person | None
    status: RobotRunStatus
    queue_position: int | None
    ready_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error: str | None = Field(description="Arabic")


class RobotRunDetail(RobotRunItem):
    steps: list[RobotRunStepOut]


class RobotStepEvent(BaseModel):
    """`robot_step` event of the case stream."""
    run_id: int
    step: RobotRunStepOut


class CaseStateEvent(BaseModel):
    """`case` event of the case stream."""
    id: int
    state: CaseState
    current_step: CurrentStep | None


class AccountRef(BaseModel):
    key: str
    display_name_ar: str


class AccountQueue(BaseModel):
    account: AccountRef
    active: RobotRunItem | None
    queued: list[RobotRunItem]


class AbandonBody(BaseModel):
    token: str = Field(max_length=200, description="launch_token from the launch block")


class DiagnosticsAccount(BaseModel):
    key: str
    display_name_ar: str
    nafath_owner: Person | None
    robot_operator: Person | None
    active: RobotRunItem | None
    queued_count: int
    last_run: RobotRunItem | None


class DiagnosticsRobot(BaseModel):
    key: str
    display_name_ar: str
    process_name: str
    action: str
    mode: str
    provider: str
    step_key: str
    account_key: str
    is_active: bool
    last_status: RobotRunStatus | None
    last_error_code: str | None


class DiagnosticsConfig(BaseModel):
    https: bool = Field(description="Web origins and callback URL are all HTTPS")
    callback_base_url: str
    start_timeout_minutes: int
    stale_minutes: int
    heartbeat_seconds: int
    heartbeat_timeout_seconds: int


class RobotDiagnostics(BaseModel):
    accounts: list[DiagnosticsAccount]
    robots: list[DiagnosticsRobot]
    config: DiagnosticsConfig
    recent_failures: list[RobotRunItem] = Field(description="Last 10 failed/expired runs")


class PortalAccountPeople(BaseModel):
    nafath_owner_user_id: int | None
    robot_operator_user_id: int | None = Field(description="Must hold the robot_operator role")


class PortalAccountOut(BaseModel):
    key: str
    display_name_ar: str
    nafath_owner_user_id: int | None
    robot_operator_user_id: int | None


class CallbackStepOut(BaseModel):
    seq: int
    status: RobotStepStatus


class CallbackFileOut(BaseModel):
    file_id: int


class CallbackResult(BaseModel):
    status: Literal["done", "failed"]
    output: dict[str, str] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
