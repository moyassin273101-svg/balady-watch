"""P2 read endpoints: assets, dashboard summary, renewal cases (docs/API_CONTRACT_P2.md).

Lists take limit/offset and return the number of matching rows in X-Total-Count. Every
query is limited to the caller's tenant and branch scope; a case outside the scope is a 404.
"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.portals import adapter_for_kind, asset_kinds, kind_labels
from app.services.access import Principal
from app.services.agent_steps import list_agent_steps
from app.services.assets import AssetFilters, list_assets, summary
from app.services.cases import CaseFilters, get_case, list_cases
from app.services.robot_views import annotate_robot_tasks

from .deps import get_db, require
from .schemas import (
    AssetItem,
    AssetKindOut,
    CaseDetail,
    CaseItem,
    CaseState,
    DashboardSummary,
)
from .schemas_common import INT32_MAX, DbId
from .schemas_dashboard import LicenseBand
from .schemas_live import AgentStepOut

router = APIRouter()

TOTAL_HEADER = "X-Total-Count"
CASE_NOT_FOUND = "هذه الحالة غير موجودة"
Limit = Annotated[int, Query(ge=1, le=200, description="Page size")]
Offset = Annotated[int, Query(ge=0, le=INT32_MAX)]
AssetKind = Annotated[str | None, Query(max_length=64, description="Asset kind key "
                                                                   "(GET /asset-kinds)")]


def _known_kind(kind: str | None) -> str | None:
    if kind is not None and kind not in asset_kinds():
        raise HTTPException(422, detail=f"نوع الأصل غير معروف: {kind}")
    return kind


@router.get("/asset-kinds", response_model=list[AssetKindOut], tags=["assets"])
def get_asset_kinds(_principal: Principal = Depends(require("assets", "read"))) -> list[dict]:
    """Every asset kind with its Arabic label and its portal (one Portal Adapter each)."""
    out = []
    for key, label in kind_labels().items():
        adapter = adapter_for_kind(key)
        out.append({"key": key, "label_ar": label, "portal": adapter.key if adapter else None,
                    "template_kind": adapter.template.kind if adapter else None})
    return out


@router.get("/assets", response_model=list[AssetItem], tags=["assets"])
def get_assets(response: Response,
               kind: AssetKind = None,
               branch_code: Annotated[str | None, Query(max_length=64)] = None,
               region: Annotated[str | None, Query(
                   max_length=32, pattern=r"^[\w-]+$",
                   description="Region code; `-`: branches without a region")] = None,
               band: Annotated[LicenseBand | None, Query(
                   description="The dashboard's band (one per license, server rule and "
                               "Riyadh date): the list total equals the card's count")] = None,
               status: Annotated[str | None, Query(max_length=32)] = None,
               expires_within: Annotated[int | None, Query(ge=0, le=3650,
                                                           description="Days")] = None,
               expired: bool | None = None,
               expires_from: Annotated[date | None, Query(
                   description="Expiry on or after this date (inclusive)")] = None,
               expires_to: Annotated[date | None, Query(
                   description="Expiry on or before this date (inclusive)")] = None,
               include_archived: Annotated[bool, Query(
                   description="Also the superseded versions (history)")] = False,
               q: Annotated[str | None, Query(max_length=100,
                                              description="Number or branch")] = None,
               limit: Limit = 50, offset: Offset = 0,
               principal: Principal = Depends(require("assets", "read")),
               db: Session = Depends(get_db)) -> list[dict]:
    """Licenses and other assets. **Order (part of the contract): `expiry_date` ascending,
    then `id` ascending**, so pages are stable. Header X-Total-Count. Archived (superseded)
    versions are left out unless include_archived=true. `expires_from` after `expires_to`:
    422."""
    if expires_from and expires_to and expires_from > expires_to:
        raise HTTPException(422, detail="تاريخ بداية الانتهاء بعد تاريخ نهايته")
    items, total = list_assets(
        db, principal.branch_scope("assets", "read"),
        AssetFilters(kind=_known_kind(kind), branch_code=branch_code, region=region, status=status,
                     band=band,
                     expires_within=expires_within, expired=expired, q=q,
                     expires_from=expires_from, expires_to=expires_to,
                     include_archived=include_archived),
        limit=limit, offset=offset, tenant_id=principal.tenant_id)
    response.headers[TOTAL_HEADER] = str(total)
    return items


@router.get("/dashboard/summary", response_model=DashboardSummary, tags=["dashboard"])
def get_dashboard_summary(principal: Principal = Depends(require("assets", "read")),
                          db: Session = Depends(get_db)) -> dict:
    """KPIs over the caller's scope. Case/task counts are empty without cases:read."""
    case_scope = (principal.branch_scope("cases", "read")
                  if principal.can_any("cases", "read") else frozenset())
    return summary(db, principal.branch_scope("assets", "read"), case_scope,
                   tenant_id=principal.tenant_id)


@router.get("/cases", response_model=list[CaseItem], tags=["cases"])
def get_cases(response: Response,
              state: Annotated[list[CaseState] | None, Query()] = None,
              branch_code: Annotated[str | None, Query(max_length=64)] = None,
              region: Annotated[str | None, Query(max_length=32,
                                                  description="Region code")] = None,
              asset_kind: AssetKind = None,
              assignee_id: DbId | None = Query(None, description="Assignee of an open step"),
              overdue: bool | None = None,
              limit: Limit = 50, offset: Offset = 0,
              principal: Principal = Depends(require("cases", "read")),
              db: Session = Depends(get_db)) -> list[dict]:
    """Renewal cases: overdue first, then fewest days left. Header X-Total-Count."""
    items, total = list_cases(
        db, principal.branch_scope("cases", "read"),
        CaseFilters(states=tuple(state or ()), branch_code=branch_code, region=region,
                    asset_kind=_known_kind(asset_kind), assignee_id=assignee_id, overdue=overdue),
        limit=limit, offset=offset, tenant_id=principal.tenant_id)
    response.headers[TOTAL_HEADER] = str(total)
    return items


@router.get("/cases/{case_id}", response_model=CaseDetail, tags=["cases"],
            responses={404: {"description": "Not found or outside the caller's scope"}})
def get_case_detail(case_id: DbId,
                    principal: Principal = Depends(require("cases", "read")),
                    db: Session = Depends(get_db)) -> dict:
    """A case with its timeline (every template step) and documents."""
    detail = get_case(db, case_id, principal.branch_scope("cases", "read"),
                      tenant_id=principal.tenant_id)
    if detail is None:
        raise HTTPException(404, detail=CASE_NOT_FOUND)
    return annotate_robot_tasks(db, principal, detail)


@router.get("/cases/{case_id}/agent-steps", response_model=list[AgentStepOut], tags=["cases"],
            responses={404: {"description": "Not found or outside the caller's scope"}})
def get_case_agent_steps(case_id: DbId, response: Response,
                         limit: Limit = 50, offset: Offset = 0,
                         principal: Principal = Depends(require("cases", "read")),
                         db: Session = Depends(get_db)) -> list[dict]:
    """The Renewal Agent's decisions on the case, newest first. Header X-Total-Count."""
    found = list_agent_steps(db, case_id, principal.branch_scope("cases", "read"),
                             limit=limit, offset=offset, tenant_id=principal.tenant_id)
    if found is None:
        raise HTTPException(404, detail=CASE_NOT_FOUND)
    items, total = found
    response.headers[TOTAL_HEADER] = str(total)
    return items
