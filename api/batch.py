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
from app.services import violation_snapshot
from app.services.masar_replies import reply_results
from app.services.masar_results import open_results
from app.services.masar_work import MASAR_CONTRACT_VERSION, OPEN, READ, claim

from .deps import get_db
from .ratelimit import limit_anonymous, limit_robot_batch
from .schemas_masar import BatchResultsIn, BatchResultsOut, BatchWorkIn, BatchWorkOut
from .schemas_robot_clients import BatchCheckOut
from .schemas_violations import SnapshotIn, SnapshotOut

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


WORK_ACTIONS = (OPEN, READ)                          # leased work (MASAR_ROBOT_CONTRACT.md)
SNAPSHOT_ACTIONS = (violation_snapshot.ACTION,)      # daily lists (SNAPSHOT_CONTRACT.md)
WRONG_ROUTE_AR = "هذا المسار لا يخص هذا الإجراء"
SNAPSHOT_MISMATCH_AR = ("إصدار عقد روبوت اللقطة ({sent}) يختلف عن إصدار المنصة ({ours})؛ "
                        "حدّث الروبوت. لم يُسجَّل شيء")


def _only(action: str, allowed: tuple[str, ...]) -> None:
    if action not in allowed:
        raise HTTPException(404, detail=WRONG_ROUTE_AR)


MISMATCH_AR = ("إصدار عقد روبوت مسار ({sent}) يختلف عن إصدار المنصة ({ours})؛ حدّث الروبوت. "
               "لم يُسجَّل شيء")


@router.post("/{action}/work", response_model=BatchWorkOut, responses=REFUSALS)
def work(action: Action, body: BatchWorkIn, client: RobotClient = Depends(batch_client),
         db: Session = Depends(get_db)) -> dict:
    """Claim the items waiting for this action, for a lease (`claimed_until`)."""
    _only(action, WORK_ACTIONS)
    return claim(db, client, action, body.limit, body.request_key)


@router.post("/{action}/results", response_model=BatchResultsOut,
             responses={**REFUSALS, 409: {"description": "ROBOT_CONTRACT_MISMATCH"}})
def results(action: Action, body: BatchResultsIn, client: RobotClient = Depends(batch_client),
            db: Session = Depends(get_db)) -> dict:
    """One verdict per item; each item is its own transaction."""
    _only(action, WORK_ACTIONS)
    if body.contract_version != MASAR_CONTRACT_VERSION:
        raise HTTPException(409, detail=MISMATCH_AR.format(sent=body.contract_version[:16],
                                                           ours=MASAR_CONTRACT_VERSION))
    handler = open_results if action == OPEN else reply_results
    return {"items": handler(db, client, body.model_dump(exclude_none=True))}


@router.post("/{action}/snapshot", response_model=SnapshotOut,
             responses={**REFUSALS, 409: {"description": "ROBOT_CONTRACT_MISMATCH"}})
def snapshot(action: Action, body: SnapshotIn, client: RobotClient = Depends(batch_client),
             db: Session = Depends(get_db)) -> dict:
    """A snapshot robot's page of the day's list (at most 100 items): one verdict per item,
    each its own transaction; idempotent. The tenant is the token's."""
    _only(action, SNAPSHOT_ACTIONS)
    if body.contract_version != violation_snapshot.CONTRACT_VERSION:
        raise HTTPException(409, detail=SNAPSHOT_MISMATCH_AR.format(
            sent=body.contract_version[:16], ours=violation_snapshot.CONTRACT_VERSION))
    return {"items": violation_snapshot.ingest(db, client, body.model_dump())}
