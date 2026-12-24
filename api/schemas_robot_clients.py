"""Request and response models of the robot clients (/admin/robot-clients) and the batch
robot routes' check (/rpa/batch/{action}/check). Messages for people come from
app.services.robot_clients (Arabic)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import UtcDateTime

BatchAction = Literal["masar_open_request", "masar_read_reply", "balady_violations"]


class RobotClientOut(BaseModel):
    key: str
    display_name_ar: str
    actions: list[BatchAction]
    is_active: bool
    expires_at: UtcDateTime
    created_at: UtcDateTime
    rotated_at: UtcDateTime | None
    revoked_at: UtcDateTime | None
    last_used_at: UtcDateTime | None


class RobotClientIssued(RobotClientOut):
    token: str = Field(description="The robot's token, shown this once: store it in the "
                                   "Orchestrator credential asset. Only its SHA-256 is kept.")


class RobotClientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]+$")
    display_name_ar: str = Field(min_length=1, max_length=200)
    actions: list[BatchAction] = Field(min_length=1, max_length=2)
    days: int = Field(365, ge=1, le=365, description="Validity in days (at most a year)")


class RobotClientRotate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: int = Field(365, ge=1, le=365, description="Validity of the new token in days")


class BatchCheckOut(BaseModel):
    client_key: str
    action: BatchAction
    expires_at: UtcDateTime
