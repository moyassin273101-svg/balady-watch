"""Admin API: which renewal template version a tenant's new cases use (renewal v4 §a).

Tenant-wide admins only (case_settings:manage); the tenant is the principal's. A change is
audited (`case_settings.renewal_version`), a 409 refusal too. Open cases keep their version.
"""
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CaseSetting
from app.services import renewal_version as svc
from app.services.access import Principal
from app.services.audit import Actor

from .deps import get_db, require_global
from .errors import ErrorOut
from .schemas_case_settings import RenewalVersionOut, RenewalVersionSet

router = APIRouter(prefix="/admin", tags=["admin"])
manage = require_global("case_settings", "manage")
Kind = Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]+$")]
REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut,
          "description": "No renewal template with several versions has this kind"},
    409: {"model": ErrorOut, "description": "The version needs an account or an active robot the tenant lacks "
                         "(the Arabic detail lists them)"},
    422: {"description": "A version the platform does not have"}}


def _out(db: Session, tid: str, choice: svc.Choice) -> dict:
    when = db.scalars(select(CaseSetting.updated_at).where(
        CaseSetting.tenant_id == tid, CaseSetting.template_kind == choice.template_kind)).first()
    return {"template_kind": choice.template_kind, "version": choice.version,
            "versions": list(choice.versions), "default": choice.default, "updated_at": when}


@router.get("/renewal-versions", response_model=list[RenewalVersionOut])
def list_versions(db: Session = Depends(get_db),
                  principal: Principal = Depends(manage)) -> list[dict]:
    return [_out(db, principal.tenant_id, c) for c in svc.choices(db, principal.tenant_id)]


@router.put("/renewal-versions/{template_kind}", response_model=RenewalVersionOut,
            responses=REFUSALS)
def set_version(template_kind: Kind, body: RenewalVersionSet, db: Session = Depends(get_db),
                principal: Principal = Depends(manage)) -> dict:
    try:
        choice = svc.set_version(db, principal.tenant_id, template_kind, body.version,
                                 Actor(principal.email, principal.user_id))
    except svc.VersionError as e:
        db.rollback()
        raise HTTPException(e.status, detail=e.message) from None
    return _out(db, principal.tenant_id, choice)
