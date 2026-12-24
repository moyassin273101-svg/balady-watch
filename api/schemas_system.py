"""Models of /system routes."""
from pydantic import BaseModel

from .schemas_common import UtcDateTime


class DailyJobStatus(BaseModel):
    job: str
    last_success_at: UtcDateTime | None
    stale: bool
    stale_after_hours: int
