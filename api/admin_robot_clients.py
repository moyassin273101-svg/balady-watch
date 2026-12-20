"""Admin API: robot clients, the tokens of the daily batch robots (renewal v4 design §g).

Tenant-wide admins only (robots:manage). Create and rotate return the token once, with
`Cache-Control: no-store`; nothing else ever returns it. Every change is in audit_log.
"""
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy.orm import Session

from app.models import RobotClient
from app.services import robot_clients as svc
from app.services.access import Principal
from app.services.audit import Actor

from .deps import get_db, require_global
from .schemas_robot_clients import (
    RobotClientCreate,
    RobotClientIssued,
    RobotClientOut,
    RobotClientRotate,
)

router = APIRouter(prefix="/admin", tags=["admin"])
manage = require_global("robots", "manage")
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown robot client"}}
NO_STORE = "no-store"
ClientKey = Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]+$")]


def _actor(principal: Principal) -> Actor:
    return Actor(principal.email, principal.user_id)


def _fail(e: svc.RobotClientError, db: Session) -> HTTPException:
    db.rollback()
    return HTTPException(e.status, detail=e.message)


def _out(c: RobotClient) -> dict:
    return {"key": c.key, "display_name_ar": c.display_name_ar, "actions": c.actions,
            "is_active": c.is_active, "expires_at": c.expires_at,
            "created_at": c.created_at, "rotated_at": c.rotated_at,
            "revoked_at": c.revoked_at, "last_used_at": c.last_used_at}


def _issued(issued: svc.Issued, response: Response) -> dict:
    response.headers["Cache-Control"] = NO_STORE
    return {**_out(issued.client), "token": issued.token}


@router.get("/robot-clients", response_model=list[RobotClientOut])
def list_robot_clients(principal: Principal = Depends(manage),
                       db: Session = Depends(get_db)) -> list[dict]:
    """Every robot client of the tenant, without tokens."""
    return [_out(c) for c in svc.list_clients(db, principal.tenant_id)]


@router.post("/robot-clients", response_model=RobotClientIssued, status_code=201,
             responses={409: {"description": "Key taken"}})
def create_robot_client(body: RobotClientCreate, response: Response,
                        principal: Principal = Depends(manage),
                        db: Session = Depends(get_db)) -> dict:
    """A new robot client; the token is in this response only."""
    try:
        issued = svc.create(db, principal.tenant_id, _actor(principal), key=body.key,
                            display_name_ar=body.display_name_ar, actions=list(body.actions),
                            days=body.days)
    except svc.RobotClientError as e:
        raise _fail(e, db) from None
    db.commit()
    return _issued(issued, response)


@router.post("/robot-clients/{key}/rotate", response_model=RobotClientIssued,
             responses={**NOT_FOUND, 409: {"description": "Revoked"}})
def rotate_robot_client(key: ClientKey, body: RobotClientRotate, response: Response,
                        principal: Principal = Depends(manage),
                        db: Session = Depends(get_db)) -> dict:
    """A new token; the old one stops working at once."""
    try:
        issued = svc.rotate(db, principal.tenant_id, _actor(principal), key, body.days)
    except svc.RobotClientError as e:
        raise _fail(e, db) from None
    db.commit()
    return _issued(issued, response)


@router.post("/robot-clients/{key}/revoke", response_model=RobotClientOut,
             responses={**NOT_FOUND, 409: {"description": "Already revoked"}})
def revoke_robot_client(key: ClientKey, principal: Principal = Depends(manage),
                        db: Session = Depends(get_db)) -> dict:
    """The token stops working for good (no un-revoke: create a new client)."""
    try:
        client = svc.revoke(db, principal.tenant_id, _actor(principal), key)
    except svc.RobotClientError as e:
        raise _fail(e, db) from None
    db.commit()
    return _out(client)

