"""Admin API: case triggers, the link between a license situation (expiring, suspended,
cancelled) and the case template and robot that run for it. The situations and the templates
are code; admins change only the link.

Tenant-wide admins only (case_triggers:manage). Every change is in audit_log with before and
after. No create and no delete: the rows are the product of kinds and situations.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CaseTrigger, User
from app.portals.registry import kind_labels, templates_for
from app.services import case_triggers as triggers
from app.services.access import Principal
from app.services.audit import Actor
from app.templates import TRIGGER_LABELS_AR

from .deps import get_db, require_global
from .schemas_common import DbId
from .schemas_triggers import CaseTriggerOut, CaseTriggerPatch

router = APIRouter(prefix="/admin", tags=["admin"])

manage = require_global("case_triggers", "manage")
UPDATE_REFUSALS = {
    404: {"description": "Unknown link, or a robot that is not this tenant's"},
    422: {"description": "A template outside the allow-list, a disabled or incompatible "
                         "robot, or an explicit null for template_key / enabled"}}


def _out(db: Session, row: CaseTrigger) -> CaseTriggerOut:
    tid = row.tenant_id
    allowed = templates_for(row.asset_kind, row.trigger)
    robots = [(t, r) for t in allowed for r in triggers.compatible_robots(db, tid, t)]
    editor = db.scalars(select(User).where(
        User.tenant_id == tid, User.id == row.updated_by)).first() if row.updated_by else None
    return CaseTriggerOut(
        id=row.id, asset_kind=row.asset_kind,
        asset_kind_ar=kind_labels().get(row.asset_kind, row.asset_kind),
        trigger=row.trigger, trigger_ar=TRIGGER_LABELS_AR[row.trigger],
        template_key=row.template_key, robot_definition_id=row.robot_definition_id,
        robot_usable=(row.robot_definition_id is None
                      or any(r.id == row.robot_definition_id and t.kind == row.template_key
                             for t, r in robots)),
        enabled=row.enabled, updated_by=(editor.display_name or editor.email) if editor else None,
        updated_at=row.updated_at,
        templates=[{"key": t.kind, "name_ar": t.name,
                    "robot_step_key": triggers.robot_step_key(t)} for t in allowed],
        robots=[{"id": r.id, "key": r.key, "display_name_ar": r.display_name_ar,
                 "template_key": t.kind} for t, r in robots])


@router.get("/case-triggers", response_model=list[CaseTriggerOut])
def list_case_triggers(principal: Principal = Depends(manage),
                       db: Session = Depends(get_db)) -> list[CaseTriggerOut]:
    """One row per license kind and situation that has a template. Missing rows are created
    with their defaults: expiring enabled (today's renewal), suspended and cancelled
    disabled, a violation's (unpaid_fine, objection) enabled: a person's button opens them."""
    rows = triggers.ensure_defaults(db, principal.tenant_id)
    db.commit()
    return [_out(db, r) for r in rows]


@router.patch("/case-triggers/{trigger_id}", response_model=CaseTriggerOut,
              responses=UPDATE_REFUSALS)
def update_case_trigger(trigger_id: DbId, body: CaseTriggerPatch,
                        principal: Principal = Depends(manage),
                        db: Session = Depends(get_db)) -> CaseTriggerOut:
    """Change the template, the robot, or enable/disable. New cases only: a running case
    keeps the template and the robot it started with."""
    sent = body.model_dump(exclude_unset=True)
    if any(sent.get(f, True) is None for f in ("template_key", "enabled")):
        raise HTTPException(422, detail="لا يُقبل إرسال قيمة فارغة للقالب أو للتفعيل")
    try:
        row = triggers.update(db, principal.tenant_id,
                              Actor(principal.email, principal.user_id), trigger_id, **sent)
    except triggers.TriggerError as e:
        db.rollback()
        raise HTTPException(e.status, detail=e.message) from None
    return _out(db, row)
