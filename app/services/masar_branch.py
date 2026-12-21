"""The licensing manager confirms a branch's name in Masar (renewal v4 design §j.1).

When the Masar robot is unsure which branch of Masar's list is ours it opens nothing and
reports BRANCH_MATCH_UNCERTAIN; the task goes to the licensing manager as `escalated`, with
that code in `check_result` (any other escalation, e.g. three failures, has none). They
confirm the name (one of the robot's candidates or typed, at most 200 characters). The name
is stored on the branch (audited `branch.masar_name`) and the task waits for the robot
again: the next daily run offers it with `masar_branch_name` set. Commits.
"""
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MasarRequest, Task
from app.services import audit
from app.services.access import Principal
from app.services.agent_steps import record_agent_step
from app.services.events import emit
from app.services.handoff import HandoffError, set_case_state, touch
from app.services.human_tasks import _allowed, _task
from app.services.masar_results import UNCERTAIN
from app.services.masar_work import OPEN, definitions, set_fields
from app.timeutil import utc_now

MAX_NAME = 200
NOT_WAITING_AR = "هذه المهمة ليست بانتظار تأكيد اسم الفرع في مسار"
NAME_AR = f"اكتب اسم الفرع كما يظهر في مسار (حتى {MAX_NAME} حرف)"


def _clean(name: str) -> str:
    text = " ".join((name or "").split())
    if not 0 < len(text) <= MAX_NAME:
        raise HandoffError(NAME_AR, 422)
    return text


def confirm_branch(session: Session, principal: Principal, task_id: int, name: str) -> Task:
    """Store the confirmed Masar name on the task's branch and hand the task back to the
    Masar robot. 404 out of scope, 403 not the caller's, 409 not waiting for a name."""
    task = _task(session, principal, task_id)
    _allowed(principal, task, "tasks", "complete")
    tid = principal.tenant_id
    opened = session.scalars(select(MasarRequest.id).where(
        MasarRequest.tenant_id == tid, MasarRequest.case_id == task.case_id)).first()
    reason = task.check_result.get("code") if isinstance(task.check_result, dict) else None
    if (task.state != "escalated" or opened is not None or reason != UNCERTAIN
            or task.step.key not in definitions(session, tid, OPEN)):
        raise HandoffError(NOT_WAITING_AR, 409)
    text = _clean(name)
    branch = task.case.asset.branch
    before = branch.masar_branch_name
    set_fields(branch, masar_branch_name=text)
    set_fields(task, state="pending", assignee_id=None, assigned_at=None, due_at=None,
               check_result=None, sla_stage=0, batch_attempts=0, batch_claim_id=None,
               batch_claimed_until=None, batch_request_key=None, batch_client_id=None)
    at = utc_now()
    set_case_state(session, task.case, "in_progress")
    touch(session, task)
    record_agent_step(session, tid, cast(int, task.case_id), tool="masar_batch",
                      summary_ar=f"أُكّد اسم الفرع في مسار: {text}؛ يعود الطلب إلى روبوت مسار",
                      decision="info", confidence=1.0, task_id=cast(int, task.id), at=at,
                      output_json={"masar_branch_name": text}, commit=False)
    audit.record(session, tid, audit.Actor(principal.email, principal.user_id),
                 "branch.masar_name", "branch", branch.id,
                 before={"masar_branch_name": before},
                 after={"masar_branch_name": text, "task_id": task.id})
    emit(session, tid, cast(int, task.case_id), "task", {"task_id": task.id})
    session.commit()
    return task
