"""Batch robot routes (renewal v4 design §c, §g): `/api/v1/rpa/batch/{action}/...`.

Only a robot client token reaches them (`Authorization: Bearer bwr_...`), never a user's
Keycloak session, and only for the actions the client holds; the client's row gives the
tenant. The contract: docs/rpa/MASAR_ROBOT_CONTRACT.md.
"""
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request
from sqlalchemy.orm import Session

from app import log_context
from app.models import BATCH_ACTIONS, RobotClient
from app.services import robot_clients as svc
from app.services.masar_results import open_results
from app.services.masar_work import MASAR_CONTRACT_VERSION, OPEN, claim

from .deps import get_db
from .ratelimit import limit_anonymous, limit_robot_batch
from .schemas_masar import BatchResultsIn, BatchResultsOut, BatchWorkIn, BatchWorkOut
from .schemas_robot_clients import BatchCheckOut

router = APIRouter(prefix="/rpa/batch", tags=["robot-batch"])
NOT_FOUND = "هذا الإجراء غير موجود"
Authorization = Annotated[str | None, Header(description="Bearer <robot client token>")]
Action = Annotated[str, Path(max_length=64)]
REFUSALS: dict[int | str, dict[str, Any]] = {401: {"description": "No, unknown, revoked or expired robot token"},
            403: {"description": "The robot client does not hold this action"},
            404: {"description": "Unknown action"}}


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def batch_client(request: Request, action: Action, authorization: Authorization = None,
                 db: Session = Depends(get_db)) -> RobotClient:
    """The robot client calling this action: counted per address first (bad tokens), then
    per client. 404 for an unknown action, 401 for a bad token, 403 for another action."""
    if action not in BATCH_ACTIONS:
        raise HTTPException(404, detail=NOT_FOUND)
    limit_anonymous(request)
    try:
        client = svc.authenticate(db, _bearer(authorization), action)
    except svc.RobotClientError as e:
        db.rollback()
        headers = {"WWW-Authenticate": "Bearer"} if e.status == 401 else None
        raise HTTPException(e.status, detail=e.message, headers=headers) from None
    log_context.bind(tenant_id=client.tenant_id)
    limit_robot_batch(cast(int, client.id))
    return client


@router.get("/{action}/check", response_model=BatchCheckOut, responses=REFUSALS)
def check(action: Action, client: RobotClient = Depends(batch_client)) -> dict:
    """The robot checks its token and action before its daily run. Changes nothing but the
    client's last use."""
    return {"client_key": client.key, "action": action, "expires_at": client.expires_at}


NOT_YET_AR = "قراءة إفادات مسار غير متاحة بعد في المنصة"


def _available(action: str) -> None:
    """masar_read_reply's work and results come with the next PR (3b, the reply robot)."""
    if action != OPEN:
        raise HTTPException(404, detail=NOT_YET_AR)


MISMATCH_AR = ("إصدار عقد روبوت مسار ({sent}) يختلف عن إصدار المنصة ({ours})؛ حدّث الروبوت. "
               "لم يُسجَّل شيء")


@router.post("/{action}/work", response_model=BatchWorkOut, responses=REFUSALS)
def work(action: Action, body: BatchWorkIn, client: RobotClient = Depends(batch_client),
         db: Session = Depends(get_db)) -> dict:
    """Claim the items waiting for this action, for a lease (`claimed_until`)."""
    _available(action)
    return claim(db, client, action, body.limit, body.request_key)


@router.post("/{action}/results", response_model=BatchResultsOut,
             responses={**REFUSALS, 409: {"description": "ROBOT_CONTRACT_MISMATCH"}})
def results(action: Action, body: BatchResultsIn, client: RobotClient = Depends(batch_client),
            db: Session = Depends(get_db)) -> dict:
    """One verdict per item; each item is its own transaction."""
    _available(action)
    if body.contract_version != MASAR_CONTRACT_VERSION:
        raise HTTPException(409, detail=MISMATCH_AR.format(sent=body.contract_version[:16],
                                                           ours=MASAR_CONTRACT_VERSION))
    return {"items": open_results(db, client, body.model_dump(exclude_none=True))}
