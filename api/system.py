"""The platform's own health as a tenant admin sees it: the scheduled daily job."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.services import daily_job
from app.services.access import Principal

from .deps import get_db, require_global
from .schemas_system import DailyJobStatus

router = APIRouter(tags=["system"])


@router.get("/system/daily-job", response_model=DailyJobStatus)
def get_daily_job(principal: Principal = Depends(require_global("checks", "run")),
                  db: Session = Depends(get_db)) -> dict:
    """The scheduled daily job (daily check + intake cleanup) of the caller's tenant: its last
    success and whether it is late (no success for more than `stale_after_hours`). Manual
    runs (the check button, the CLI) do not count as the schedule's success."""
    return daily_job.status(db, principal.tenant_id)
