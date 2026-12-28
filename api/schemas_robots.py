"""Response and request models of the robot endpoints (docs/API_CONTRACT_P2.md "Endpoints —
robot runs" and "robot callbacks"). The shared models are in api.schemas."""
from typing import Literal

from pydantic import BaseModel, Field

from .schemas import Person, RobotRef
from .schemas_common import DbId, UtcDateTime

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
    start_before: UtcDateTime | None
    launch: RobotLaunch | None = Field(description="null while queued, or while a ready run waits for a robot console")


class RobotRunStepOut(BaseModel):
    seq: int
    name: str = Field(description="The contract's step name (open_portal...), for code")
    name_ar: str = Field(description="The step's Arabic label, for people")
    status: RobotStepStatus
    message: str | None
    at: UtcDateTime
    screenshot_url: str | None = Field(description="Pre-signed GET URL, 15 minutes")


class RobotRunItem(BaseModel):
    id: int
    task_id: int | None = Field(description="null outside the caller's branch scope")
    case_id: int | None
    case_ref: str | None
    branch_code: str | None
    robot: RobotRef
    action: str
    mode: Literal["attended", "unattended", "batch"]
    provider: Literal["uipath", "mock"]
    portal_account: str
    requested_by: Person | None
    status: RobotRunStatus
    queue_position: int | None
    ready_at: UtcDateTime | None
    started_at: UtcDateTime | None
    finished_at: UtcDateTime | None
    error_code: str | None
    error: str | None = Field(description="Arabic")
    can_cancel: bool = Field(description="The caller may cancel it now: the run is queued, "
                                         "ready or running, and the caller is the account's "
                                         "robot operator or holds robots:cancel_any")


class RobotRunDetail(RobotRunItem):
    steps: list[RobotRunStepOut]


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
    last_robot_version: str | None = Field(description="out_RobotVersion of the last run "
                                                       "that reported one")
    last_contract_version: str | None = Field(description="out_ContractVersion of the last "
                                                          "robot result (null = not sent)")
    contract_warning: str | None = Field(description="Arabic warning: the last result had no "
                                                     "or another contract version")


class DiagnosticsConfig(BaseModel):
    https: bool = Field(description="Web origins and callback URL are all HTTPS")
    callback_base_url: str
    start_timeout_minutes: int
    stale_minutes: int
    heartbeat_seconds: int
    heartbeat_timeout_seconds: int
    contract_version: int = Field(description="The robot contract version the platform "
                                              "speaks (ROBOT_CONTRACT_VERSION)")


class RobotDiagnostics(BaseModel):
    accounts: list[DiagnosticsAccount]
    robots: list[DiagnosticsRobot]
    config: DiagnosticsConfig
    recent_failures: list[RobotRunItem] = Field(description="Last 10 failed/expired runs")


class PortalAccountPeople(BaseModel):
    nafath_owner_user_id: DbId | None
    robot_operator_user_id: DbId | None = Field(description="Must hold the robot_operator role")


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
    contract_version: str | None = Field(
        None, max_length=16,
        description="out_ContractVersion: the contract version the robot implements. A "
                    "different one fails the run with ROBOT_CONTRACT_MISMATCH; missing is "
                    "accepted for now (diagnostics warning)")
    robot_version: str | None = Field(None, max_length=64,
                                      description="out_RobotVersion: the robot's own version")
