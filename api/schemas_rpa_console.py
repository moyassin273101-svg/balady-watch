"""Models of the robot console routes (/rpa/console)."""
from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import DbId, UtcDateTime
from .schemas_robots import RobotLaunch


class ConsoleConfig(BaseModel):
    processes: list[str] = Field(description="UiPath process names this device may start "
                                             "(server configuration)")
    heartbeat_seconds: int
    start_seconds: int = Field(description="A reservation not started within this time is "
                                           "released")


class ConsoleRunReady(BaseModel):
    run_id: int
    action: str


class ConsoleReservation(BaseModel):
    run_id: int
    action: str
    reserved_at: UtcDateTime
    launch: RobotLaunch


class ConsoleHeartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: DbId | None = Field(None, description="The run this device is executing; "
                                                  "omit when idle")


class ConsoleState(BaseModel):
    state: str
    last_seen_at: UtcDateTime | None
    stop_run: bool = Field(False, description="True when the reported `run_id` (a run this "
                                              "device reserved) was cancelled, failed or "
                                              "expired: stop its process. False when idle, "
                                              "while the run is live and after its success")
