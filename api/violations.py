"""Violations read by the snapshot robot (docs/rpa/SNAPSHOT_CONTRACT.md): list and summary."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.services.access import Principal
from app.services.violations import ViolationFilters, list_violations, summary

from .cases import TOTAL_HEADER, Limit, Offset
from .deps import get_db, require
from .schemas_common import DbId
from .schemas_violations import ViolationOut, ViolationSummary

router = APIRouter(tags=["violations"])


@router.get("/violations", response_model=list[ViolationOut])
def get_violations(response: Response,
                   status: Literal["open", "objected", "closed"] | None = None,
                   branch_id: DbId | None = None,
                   needs_review: bool | None = None,
                   linked: bool | None = None,
                   invoice_status: Literal["unpaid", "paid", "none"] | None = None,
                   deadline_within: Annotated[int | None, Query(ge=0, le=365,
                                                                description="Days")] = None,
                   q: Annotated[str | None, Query(max_length=64,
                                                  description="Violation or license number")
                                ] = None,
                   limit: Limit = 50, offset: Offset = 0,
                   principal: Principal = Depends(require("assets", "read")),
                   db: Session = Depends(get_db)) -> list:
    """Order (part of the contract): objection deadline ascending (none last), then id.
    Header X-Total-Count. Unlinked violations: global scope only."""
    rows, total = list_violations(
        db, principal.tenant_id, principal.branch_scope("assets", "read"),
        ViolationFilters(status=status, branch_id=branch_id, needs_review=needs_review,
                         linked=linked, invoice_status=invoice_status,
                         deadline_within=deadline_within, q=q),
        limit=limit, offset=offset)
    response.headers[TOTAL_HEADER] = str(total)
    return rows


@router.get("/violations/summary", response_model=ViolationSummary)
def get_violations_summary(principal: Principal = Depends(require("assets", "read")),
                           db: Session = Depends(get_db)) -> dict:
    """Counts over the caller's scope: open, objection deadline within 7 days (trusted
    deadlines only), total fines of open violations, needs review, unpaid fines (count and
    total), repeated (repeat count of 2 or more), unlinked."""
    return summary(db, principal.tenant_id, principal.branch_scope("assets", "read"))
