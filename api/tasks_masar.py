"""Renewal v4 task actions (PR 4b): the licensing manager records Masar's reply by hand and
takes the closure decision. Thin routes over app.services.masar_manual and
closure_decision; both audited there."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.services import closure_decision, masar_manual
from app.services.access import Principal
from app.services.handoff import HandoffError

from .deps import get_db, require
from .schemas import TaskOut
from .schemas_common import DbId
from .schemas_masar_tasks import ClosureDecisionIn, MasarReplyIn, MasarReplyOut
from .tasks import _out

router = APIRouter(tags=["tasks"])
ERRORS: dict[int | str, dict[str, str]] = {
    403: {"description": "Not allowed on this task's branch, or not the caller's task"},
    404: {"description": "Unknown task (or target branch), or out of branch scope"},
}


def _fail(db: Session, e: HandoffError) -> HTTPException:
    db.rollback()
    return HTTPException(e.status, detail=e.message)


@router.post("/tasks/{task_id}/masar-reply", response_model=MasarReplyOut,
             responses={**ERRORS, 409: {"description": (
                 "Not a waiting reply step, no Masar request, another answer already "
                 "recorded, or the case is closed")},
                        422: {"description": "Bad text or replied_at"}})
def record_masar_reply(task_id: DbId, body: MasarReplyIn,
                       principal: Principal = Depends(require("masar_replies", "record")),
                       db: Session = Depends(get_db)) -> dict:
    """The evictions officer's reply, entered by the licensing manager; the case goes on
    as for the robot's reply (closure → the closure decision, no closure → v3's steps)."""
    try:
        task, verdict = masar_manual.record_reply(db, principal, task_id, body.closure,
                                                  body.reply_text, body.replied_at)
    except HandoffError as e:
        raise _fail(db, e) from None
    return {"verdict": verdict, "task": _out(db, principal, task)}


@router.post("/tasks/{task_id}/closure-decision", response_model=TaskOut,
             responses={**ERRORS, 409: {"description": (
                 "Not waiting for the decision, the target has a current license of the "
                 "same kind, or the target branch is inactive")},
                        422: {"description": "Missing target or reason"}})
def take_closure_decision(task_id: DbId, body: ClosureDecisionIn,
                          principal: Principal = Depends(require("closure_decisions",
                                                                 "decide")),
                          db: Session = Depends(get_db)) -> dict:
    """transfer: the license moves to another branch (number, dates and history kept);
    cancel: the license is cancelled with the reason. The case closes in the same
    transaction."""
    try:
        task = closure_decision.decide(db, principal, task_id, body.decision,
                                       body.target_branch_id, body.reason)
    except HandoffError as e:
        raise _fail(db, e) from None
    return _out(db, principal, task)
