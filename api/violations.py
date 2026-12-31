"""Violations read by the snapshot robot (docs/rpa/SNAPSHOT_CONTRACT.md): list, alerts and
summary, and the button that opens a case about one (pay the fine, object)."""
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.models import case_ref
from app.services import violation_cases
from app.services.access import Principal
from app.services.violations import ViolationFilters, list_violations, summary

from .cases import TOTAL_HEADER, Limit, Offset
from .deps import get_db, require
from .errors import refusal
from .schemas_common import DbId
from .schemas_violations import (
    AlertTopic,
    ViolationAlertOut,
    ViolationCaseIn,
    ViolationCaseOut,
    ViolationOut,
    ViolationSummary,
)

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
    rows: list[Any]
    rows, total = list_violations(
        db, principal.tenant_id, principal.branch_scope("assets", "read"),
        ViolationFilters(status=status, branch_id=branch_id, needs_review=needs_review,
                         linked=linked, invoice_status=invoice_status,
                         deadline_within=deadline_within, q=q),
        limit=limit, offset=offset)
    response.headers[TOTAL_HEADER] = str(total)
    offered = violation_cases.actions(db, principal, rows)
    return [ViolationOut.model_validate(r).model_dump() | {"case_actions": offered[r.id]}
            for r in rows]


@router.get("/violations/alerts", response_model=list[ViolationAlertOut])
def get_violation_alerts(response: Response, topic: AlertTopic | None = None,
                         limit: Limit = 50, offset: Offset = 0,
                         principal: Principal = Depends(require("assets", "read")),
                         db: Session = Depends(get_db)) -> list:
    """Alerts about violations, newest first, each with the cases it offers to open. Header
    X-Total-Count. Alerts of unlinked violations: global scope only."""
    rows, total = violation_cases.list_alerts(db, principal, topic, limit, offset)
    response.headers[TOTAL_HEADER] = str(total)
    return rows


@router.post("/violations/{violation_id}/cases", response_model=ViolationCaseOut,
             status_code=201, responses={409: {"description": (
                 "The violation is not linked, not in this situation, or the case type is "
                 "disabled; or its case already runs (`code`: violation_case_running)")}})
def open_violation_case(violation_id: DbId, body: ViolationCaseIn,
                        principal: Principal = Depends(require("violation_cases", "open")),
                        db: Session = Depends(get_db)) -> dict:
    """Open the case about this violation. Its task goes to the accountant (unpaid_fine) or
    the licensing manager (objection, due by the objection deadline) with evidence required;
    a violation repeated twice or more is escalated to the licensing manager."""
    try:
        case = violation_cases.open_case(db, principal, violation_id, body.trigger)
    except violation_cases.ViolationCaseError as e:
        db.rollback()
        raise refusal(e.status, e.message, e.code) from None
    return {"case_id": case.id, "ref": case_ref(case.id), "trigger": case.trigger}


@router.get("/violations/summary", response_model=ViolationSummary)
def get_violations_summary(principal: Principal = Depends(require("assets", "read")),
                           db: Session = Depends(get_db)) -> dict:
    """Counts over the caller's scope: open, objection deadline within 7 days (trusted
    deadlines only), total fines of open violations, needs review, unpaid fines (count and
    total), repeated (repeat count of 2 or more), unlinked."""
    return summary(db, principal.tenant_id, principal.branch_scope("assets", "read"))
