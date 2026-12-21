"""Admin API: the robot registry. Admins add the UiPath Assistant robots from the screen
(no code change): list, add, edit or (de)activate robot definitions, and the robot steps of
the Portal Adapters' templates for the step dropdown.

Tenant-wide admins only (robots:manage). Every add or edit is in audit_log. No delete.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PortalAccount, RobotDefinition
from app.services import robot_registry as registry
from app.services.access import Principal
from app.services.audit import Actor
from app.services.robot_definitions import robot_steps, version_info
from app.services.robot_errors import RobotError

from .deps import get_db, require_global
from .schemas_registry import (
    PortalAccountItem,
    RobotDefinitionCreate,
    RobotDefinitionOut,
    RobotDefinitionPatch,
    RobotStepOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])

manage = require_global("robots", "manage")
CREATE_REFUSALS = {
    409: {"description": "Key taken, process already serves the action, or another active "
                         "robot on the step"},
    422: {"description": "Unknown account, not a robot step, invalid key, or no action"}}
UPDATE_REFUSALS = {
    404: {"description": "Unknown robot"},
    409: {"description": "Process already serves the action, or another active robot on "
                         "the step"},
    422: {"description": "A field that cannot change, an empty value, or (activating) a "
                         "step outside the account's portal"}}


def _actor(principal: Principal) -> Actor:
    return Actor(principal.email, principal.user_id)


def _fail(e: RobotError, db: Session) -> HTTPException:
    db.rollback()
    return HTTPException(e.status, detail=e.message)


def _out(db: Session, d: RobotDefinition) -> RobotDefinitionOut:
    return RobotDefinitionOut(
        key=d.key, display_name_ar=d.display_name_ar, process_name=d.uipath_process_name,
        action=d.action, step_key=d.step_key, account_key=d.account_key, mode=d.mode,
        provider=d.provider, is_active=d.is_active, **version_info(db, d.tenant_id, d))


@router.get("/robot-definitions", response_model=list[RobotDefinitionOut])
def list_robot_definitions(principal: Principal = Depends(manage),
                           db: Session = Depends(get_db)) -> list[RobotDefinitionOut]:
    """Every robot, active or not, with the robot version that ran last. The adapters'
    defaults are seeded by the daily check, the seed and `set-robot-operator`."""
    return [_out(db, d) for d in registry.list_definitions(db, principal.tenant_id)]


@router.post("/robot-definitions", response_model=RobotDefinitionOut, status_code=201,
             responses=CREATE_REFUSALS)
def create_robot_definition(body: RobotDefinitionCreate,
                            principal: Principal = Depends(manage),
                            db: Session = Depends(get_db)) -> RobotDefinitionOut:
    try:
        d = registry.create_definition(db, principal.tenant_id, _actor(principal),
                                       **body.model_dump())
    except RobotError as e:
        raise _fail(e, db) from None
    db.commit()
    return _out(db, d)


@router.patch("/robot-definitions/{key}", response_model=RobotDefinitionOut,
              responses=UPDATE_REFUSALS)
def update_robot_definition(key: str, body: RobotDefinitionPatch,
                            principal: Principal = Depends(manage),
                            db: Session = Depends(get_db)) -> RobotDefinitionOut:
    """Rename, change the process, or activate/deactivate. Only the fields sent change."""
    try:
        d = registry.update_definition(db, principal.tenant_id, key, _actor(principal),
                                       body.model_dump(exclude_unset=True))
    except RobotError as e:
        raise _fail(e, db) from None
    db.commit()
    return _out(db, d)


@router.get("/robot-steps", response_model=list[RobotStepOut])
def list_robot_steps(principal: Principal = Depends(manage)) -> list[dict]:
    """The steps a robot can serve, from the Portal Adapters' templates (the dropdown)."""
    return robot_steps()


@router.get("/portal-accounts", response_model=list[PortalAccountItem])
def list_portal_accounts(principal: Principal = Depends(manage),
                         db: Session = Depends(get_db)) -> list[dict]:
    """The tenant's portal accounts for the robot form (key, portal, name; never the
    credential asset or the people)."""
    rows = db.scalars(select(PortalAccount).where(PortalAccount.tenant_id == principal.tenant_id)
                      .order_by(PortalAccount.key))
    return [{"key": a.key, "portal": a.portal, "display_name_ar": a.display_name_ar}
            for a in rows]
