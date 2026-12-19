"""The request id end to end on a real Temporal server (integration: CI's dev server).

An event written inside a request carries its id; the relay signals the case's workflow with
it; the workflow copies it onto the activities it schedules; step_case sees it in its log
fields. The workflow code itself is unchanged.
"""
import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker
from temporalio import activity
from temporalio.client import Client
from temporalio.worker import Worker

from app import log_context
from app.db import Base
from app.models import Task
from app.services import agent_checks
from app.services.events import emit
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.test_engine_temporal import _steps, _until, _world, db, temporal  # noqa: F401
from workflows import activities
from workflows.case import CaseWorkflow
from workflows.context import RequestIdInterceptor
from workflows.relay import Relay
from workflows.types import CaseInput, CheckInput, StepResult

# Cases opened on the v2 template (tests/renewal_v2.py): the relay mechanics are v2's steps.
pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("renewal_v2")]
RID = "req-e2e-0123456789"


def test_the_request_id_reaches_the_next_activity(db: Engine,  # noqa: F811
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENGINE_RELAY_SECONDS", "1")
    Base.metadata.create_all(db)
    factory = sessionmaker(bind=db)
    case_id = _world(factory)
    seen: list[str | None] = []

    @activity.defn(name="step_case")
    def step_case(case: CaseInput) -> StepResult:
        seen.append(log_context.request_id())        # the activity's log fields
        return activities.step_case(case)

    @activity.defn(name="agent_check")
    def approve(check: CheckInput) -> str:
        with factory() as s:
            agent_checks.pass_check(s, s.get(Task, check.task_id), "تمام")
            s.commit()
        return "approved"

    async def main() -> None:
        async with temporal() as plain:
            client = Client(**{**plain.config(), "interceptors": [RequestIdInterceptor()]})
            queue = f"test-{uuid.uuid4().hex[:8]}"
            stop = asyncio.Event()
            with ThreadPoolExecutor(4) as pool:
                async with Worker(client, task_queue=queue, workflows=[CaseWorkflow],
                                  activities=[step_case, approve],
                                  activity_executor=pool):
                    relay = asyncio.create_task(Relay(client, factory, queue).run(stop))
                    try:
                        await asyncio.wait_for(_until(lambda: _steps(factory, case_id)[-1:]
                                                      == ["complete_documents"]), 60)
                        with factory() as s:          # a person's request finishes a step
                            token = log_context.start(request_id=RID)
                            task = s.query(Task).filter_by(case_id=case_id,
                                                           state="assigned").one()
                            task.state = "done"
                            emit(s, T, case_id, "task", {"task_id": task.id})
                            s.commit()
                            log_context.end(token)
                        await asyncio.wait_for(_until(lambda: RID in seen), 60)
                    finally:
                        stop.set()
                        await relay

    activities.use_sessions(factory)
    try:
        asyncio.run(main())
    finally:
        activities.use_sessions(None)
