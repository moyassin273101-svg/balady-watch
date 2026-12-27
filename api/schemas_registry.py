"""Request and response models of the robot registry (/admin/robot-definitions,
/admin/robot-steps). Validation messages for people come from
app.services.robot_registry (Arabic)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RobotAction = Literal["submit_renewal", "check_status", "verify_payment", "download_license",
                      "lift_suspension", "reissue_license", "masar_open_request",
                      "masar_read_reply",
                      "read_nafath_status", "attach_documents"]


class RobotDefinitionOut(BaseModel):
    key: str
    display_name_ar: str
    process_name: str = Field(description="UiPath process name as shown in Assistant and "
                                          "Robot JS")
    action: RobotAction
    step_key: str
    account_key: str
    mode: Literal["attended", "unattended", "batch"]
    provider: Literal["uipath", "mock"]
    is_active: bool
    last_robot_version: str | None = Field(description="out_RobotVersion of the last run "
                                                       "that reported one")
    last_contract_version: str | None = Field(description="out_ContractVersion of the last "
                                                          "robot result (null = not sent)")
    contract_warning: str | None = Field(description="Arabic warning: the last result had no "
                                                     "or another contract version")


class RobotDefinitionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(max_length=64, description="snake_case, unique in the tenant")
    display_name_ar: str = Field(min_length=1, max_length=200)
    process_name: str = Field(min_length=1, max_length=128)
    step_key: str = Field(max_length=64, description="A robot step from /admin/robot-steps")
    account_key: str = Field(max_length=64)
    action: RobotAction | None = Field(None, description="Default: the step's action "
                                                         "(/admin/robot-steps)")
    mode: Literal["attended"] = "attended"
    provider: Literal["uipath", "mock"] = "uipath"
    is_active: bool = True


class RobotDefinitionPatch(BaseModel):
    """Only the fields sent change. There is no delete: send is_active=false."""
    model_config = ConfigDict(extra="forbid")
    display_name_ar: str | None = Field(None, min_length=1, max_length=200)
    process_name: str | None = Field(None, min_length=1, max_length=128)
    is_active: bool | None = None


class PortalAccountItem(BaseModel):
    """A portal account for the robot form's dropdown: no credential, no people."""
    key: str
    portal: str = Field(description="The Portal Adapter's key (balady, masar, ...)")
    display_name_ar: str


class RobotStepOut(BaseModel):
    template_kind: str
    template_name_ar: str
    step_key: str
    step_name_ar: str
    step_type: Literal["robot", "agent_check"]
    account_key: str = Field(description="The portal account of the template's adapter")
    action: RobotAction | None = Field(description="Default action for a robot on this step")
