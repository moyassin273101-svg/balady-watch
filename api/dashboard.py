"""The license dashboard (P3, docs/features/license-dashboard-api.md): counts per band in one
call, and the ranked action list. Thin layer over app.services.license_dashboard and
action_list; scoped by the caller's branches (assets:read; case figures need cases:read)."""
from collections.abc import Collection
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.services.access import Principal
from app.services.action_list import action_list
from app.services.license_dashboard import dashboard
from app.timeutil import riyadh_today

from .deps import get_db, require
from .schemas_dashboard import ActionPage, LicenseDashboard

router = APIRouter(tags=["dashboard"])
Region = Annotated[str | None, Query(max_length=32, pattern=r"^[\w-]+$",
                                     description="Region code; `-`: branches without one")]


def _case_scope(principal: Principal) -> Collection[int] | None:
    if not principal.can_any("cases", "read"):
        return frozenset()
    return principal.branch_scope("cases", "read")


@router.get("/dashboard/licenses", response_model=LicenseDashboard)
def get_license_dashboard(region: Region = None,
                          principal: Principal = Depends(require("assets", "read")),
                          db: Session = Depends(get_db)) -> dict:
    """One band per current license (cancelled > suspended > expired > 0–30 > 31–60 > 61–90
    > valid, Riyadh date): totals and the same counts by region, branch and kind, over the
    caller's branches (deactivated branches and archived versions left out). A region
    outside the caller's scope gives empty counts."""
    return dashboard(db, principal.tenant_id, principal.branch_scope("assets", "read"),
                     _case_scope(principal), region)


@router.get("/dashboard/actions", response_model=ActionPage)
def get_dashboard_actions(region: Region = None,
                          limit: Annotated[int, Query(ge=1, le=100)] = 20,
                          offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
                          principal: Principal = Depends(require("assets", "read")),
                          db: Session = Depends(get_db)) -> dict:
    """What needs a person, most urgent first (expired without a case, 0–30 days without a
    case, suspended, cancelled, overdue tasks, tasks waiting on a person, expired with a
    case), paged. Each item says where it opens (`target`: the case, else the license)."""
    day = riyadh_today()
    items, total = action_list(db, principal.tenant_id,
                               principal.branch_scope("assets", "read"),
                               _case_scope(principal), limit, offset, region, day=day)
    return {"as_of": day, "items": items, "total": total}
