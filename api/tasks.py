"""Tasks for the signed-in user (docs/API_CONTRACT_P2.md, "My Tasks"). Completing and
deciding tasks land with human tasks (P2.5)."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.services.access import Principal
from app.services.tasks import my_tasks

from .cases import TOTAL_HEADER, Limit, Offset
from .deps import get_db, require
from .schemas_live import MyTaskOut

router = APIRouter(tags=["tasks"])


@router.get("/me/tasks", response_model=list[MyTaskOut])
def get_my_tasks(response: Response, limit: Limit = 50, offset: Offset = 0,
                 principal: Principal = Depends(require("tasks", "read")),
                 db: Session = Depends(get_db)) -> list[dict]:
    """Open tasks assigned to the caller (assigned, rejected, escalated; submitted and
    checking wait for verification): overdue first, then nearest due date. Header
    X-Total-Count."""
    items, total = my_tasks(db, principal.user_id, principal.branch_scope("tasks", "read"),
                            limit=limit, offset=offset, tenant_id=principal.tenant_id)
    response.headers[TOTAL_HEADER] = str(total)
    return items
