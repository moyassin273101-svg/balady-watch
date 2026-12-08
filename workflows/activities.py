"""The case workflow's activities: thin layers over app.services.engine and the Renewal
Agent (agents.renewal.run_check). Sync functions; the worker runs them in a thread pool,
each with its own database session."""
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session
from temporalio import activity

from agents.renewal import run_check
from app.db import SessionLocal
from app.services import engine
from app.services.agent_checks import CheckError
from workflows.types import CaseInput, CheckInput, StepResult

log = logging.getLogger("balady_watch.engine")

_session_factory: Callable[[], Session] = SessionLocal


def use_sessions(factory: Callable[[], Session] | None) -> None:
    """Tests: run the activities on another database (None = the app's)."""
    global _session_factory
    _session_factory = factory or SessionLocal


@activity.defn(name="step_case")
def step_case(case: CaseInput) -> StepResult:
    with _session_factory() as session:
        nxt = engine.step_case(session, case.tenant_id, case.case_id)
    return StepResult(nxt.action, nxt.task_id, nxt.wait_seconds)


@activity.defn(name="agent_check")
def agent_check(check: CheckInput) -> str | None:
    """The Renewal Agent's decision, or None when the task no longer waits for a check
    (it moved on) or another check holds it. The agent records every outcome itself."""
    with _session_factory() as session:
        try:
            outcome = run_check(session, check.task_id, tenant_id=check.tenant_id)
        except CheckError as e:
            log.info("agent check of task %s skipped: %s", check.task_id, e.message)
            return None
    return outcome.decision if outcome is not None else None


STEP_ACTIVITIES = [step_case]
CHECK_ACTIVITIES = [agent_check]
ACTIVITIES = [*STEP_ACTIVITIES, *CHECK_ACTIVITIES]
