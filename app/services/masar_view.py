"""What a Masar step's task shows (renewal v4; the web's requests in #136): the waiting
text, what the task waits for, the robot's branch candidates and whether a Masar request
is open for the case. Read only."""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.models import MasarRequest, Task
from app.services.masar_results import UNCERTAIN
from app.services.masar_wait import waiting_ar
from app.services.masar_work import OPEN, READ, definitions

NONE: dict[str, Any] = {"waiting_ar": None, "waiting_for": None,
                        "masar_branch_candidates": None, "masar_request_open": None}


def fields(task: Task) -> dict[str, Any]:
    session = object_session(task)
    if session is None:
        return dict(NONE)
    tid = str(task.tenant_id)
    key = task.step.key
    is_open, is_read = key in definitions(session, tid, OPEN), key in definitions(session, tid,
                                                                                    READ)
    if not (is_open or is_read):
        return dict(NONE)
    result: dict[str, Any] = task.check_result if isinstance(task.check_result, dict) else {}
    branch = (is_open and task.state == "escalated" and result.get("code") == UNCERTAIN)
    return {"waiting_ar": waiting_ar(task) if is_read else None,
            "waiting_for": "masar_branch" if branch else None,
            "masar_branch_candidates": list(result.get("candidates") or []) if branch else None,
            "masar_request_open": _request_open(session, task)}


def _request_open(session: Session, task: Task) -> bool:
    return session.scalars(select(MasarRequest.id).where(
        MasarRequest.tenant_id == task.tenant_id,
        MasarRequest.case_id == task.case_id)).first() is not None
