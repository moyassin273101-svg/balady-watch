"""Request and response models of the case triggers (/admin/case-triggers)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import DbId, UtcDateTime

TriggerName = Literal["expiring", "suspended", "cancelled", "unpaid_fine", "objection"]


class TriggerTemplateOut(BaseModel):
    key: str
    name_ar: str
    robot_step_key: str | None = Field(
        description="The step a robot can be linked to; null: no robot to link (the "
                    "renewal uses each step's robot from the robot registry; a violation's "
                    "template has persons' steps only)")


class TriggerRobotOut(BaseModel):
    id: int
    key: str
    display_name_ar: str
    template_key: str = Field(description="The template whose robot step it can serve")


class CaseTriggerOut(BaseModel):
    id: int
    asset_kind: str
    asset_kind_ar: str
    trigger: TriggerName
    trigger_ar: str
    template_key: str
    robot_definition_id: int | None
    robot_usable: bool = Field(
        description="False when a robot is linked but is disabled now: new cases skip the "
                    "robot step and a person does the work")
    enabled: bool
    updated_by: str | None = Field(description="Name of the admin who changed it last; "
                                               "null for the default row")
    updated_at: UtcDateTime
    templates: list[TriggerTemplateOut] = Field(description="The allowed templates")
    robots: list[TriggerRobotOut] = Field(description="Active robots that fit a template")


class CaseTriggerPatch(BaseModel):
    """Only the fields sent change. There is no delete: send enabled=false. A new
    template_key without robot_definition_id clears the robot."""
    model_config = ConfigDict(extra="forbid")
    template_key: str | None = Field(None, min_length=1, max_length=64)
    robot_definition_id: DbId | None = Field(None, description="null removes the robot")
    enabled: bool | None = None
