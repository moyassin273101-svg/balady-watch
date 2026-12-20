"""The case workflow on a real Temporal server (integration).

Uses TEMPORAL_TEST_ADDRESS when set (e.g. the compose server: 127.0.0.1:7233, namespace
from TEMPORAL_NAMESPACE), else a Temporal dev server started by the SDK (downloaded once;
CI). The end-to-end test also needs Postgres (DATABASE_URL), like the other integration
tests."""
import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from temporalio import activity
from temporalio.client import Client
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from app.db import Base, fix_sqlite_transactions
from app.models import Asset, Branch, Case, Company, Task, Tenant
from app.services import agent_checks
from app.services.cases import open_due_cases
from app.services.events import emit
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today
from workflows import activities
from workflows.case import CaseWorkflow
from workflows.relay import Relay
from workflows.types import CaseInput, CaseRun, CheckInput, StepResult

# Cases opened on the v2 template (tests/renewal_v2.py): the relay mechanics are v2's steps.
pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("renewal_v2")]


@asynccontextmanager
async def temporal() -> AsyncIterator[Client]:
    address = os.getenv("TEMPORAL_TEST_ADDRESS")
    if address:
        yield await Client.connect(address, namespace=os.getenv("TEMPORAL_NAMESPACE",
                                                                "default"))
        return
    async with await WorkflowEnvironment.start_local() as env:
        yield env.client


def run(test: Callable[[Client, str], Awaitable[None]], acts: list) -> None:
    """Run `test` with a worker on a fresh task queue serving CaseWorkflow and `acts`."""
    async def main() -> None:
        async with temporal() as client:
            queue = f"test-{uuid.uuid4().hex[:8]}"
            with ThreadPoolExecutor(4) as pool:
                async with Worker(client, task_queue=queue, workflows=[CaseWorkflow],
                                  activities=acts, activity_executor=pool):
                    await asyncio.wait_for(test(client, queue), timeout=60)
    asyncio.run(main())


def scripted(*answers: StepResult) -> tuple[list, list]:
    """Fake activities: step_case answers in order, agent_check records its tasks."""
    queue, checks = list(answers), []

    @activity.defn(name="step_case")
    def step_case(case: CaseInput) -> StepResult:
        return queue.pop(0) if len(queue) > 1 else queue[0]

    @activity.defn(name="agent_check")
    def agent_check(check: CheckInput) -> str | None:
        checks.append(check.task_id)
        if check.task_id < 0:
            raise ApplicationError("boom", non_retryable=True)
        return "approved"
    return [step_case, agent_check], checks


async def start(client: Client, queue: str, poll: int = 3600):
    return await client.start_workflow(CaseWorkflow.run, CaseRun(T, 1, poll),
                                       id=f"case-test-{uuid.uuid4().hex}", task_queue=queue)


def test_check_then_step_until_closed() -> None:
    acts, checks = scripted(StepResult("check", 7), StepResult("closed"))

    async def test(client: Client, queue: str) -> None:
        assert await (await start(client, queue)).result() == "closed"
    run(test, acts)
    assert checks == [7]


def test_a_signal_wakes_a_waiting_case() -> None:
    acts, _ = scripted(StepResult("wait", 1), StepResult("closed"))

    async def test(client: Client, queue: str) -> None:
        handle = await start(client, queue)
        await asyncio.sleep(1)
        await handle.signal(CaseWorkflow.changed)
        assert await handle.result() == "closed"
    run(test, acts)


def test_a_timer_wakes_a_case_without_a_signal() -> None:
    acts, _ = scripted(StepResult("wait", 1, wait_seconds=1), StepResult("closed"))

    async def test(client: Client, queue: str) -> None:
        assert await (await start(client, queue)).result() == "closed"
    run(test, acts)


def test_a_failing_agent_check_never_fails_the_workflow() -> None:
    acts, checks = scripted(StepResult("check", -1), StepResult("closed"))

    async def test(client: Client, queue: str) -> None:
        assert await (await start(client, queue, poll=1)).result() == "closed"
    run(test, acts)
    assert checks == [-1]


def test_a_check_that_did_not_run_waits_instead_of_looping() -> None:
    """agent_check answers None (another check holds the task): the workflow must wait for
    a change or the timer, not call the activities again at once."""
    calls: list[int] = []

    @activity.defn(name="step_case")
    def step_case(case: CaseInput) -> StepResult:
        calls.append(1)
        return StepResult("check", 5) if len(calls) < 3 else StepResult("closed")

    @activity.defn(name="agent_check")
    def agent_check(check: CheckInput) -> str | None:
        return None

    async def test(client: Client, queue: str) -> None:
        handle = await start(client, queue, poll=2)
        began = asyncio.get_running_loop().time()
        assert await handle.result() == "closed"
        assert asyncio.get_running_loop().time() - began >= 3.5   # two 2 s waits
    run(test, [step_case, agent_check])
    assert len(calls) == 3


def test_agent_checks_run_on_their_own_task_queue() -> None:
    acts, checks = scripted(StepResult("check", 9), StepResult("closed"))
    step_only = [a for a in acts if activity._Definition.must_from_callable(a).name
                 == "step_case"]
    check_only = [a for a in acts if a not in step_only]

    async def test(client: Client, queue: str) -> None:
        check_queue = f"{queue}-checks"
        with ThreadPoolExecutor(2) as pool:
            async with Worker(client, task_queue=check_queue, activities=check_only,
                              activity_executor=pool):
                handle = await client.start_workflow(
                    CaseWorkflow.run, CaseRun(T, 1, check_queue=check_queue),
                    id=f"case-test-{uuid.uuid4().hex}", task_queue=queue)
                assert await handle.result() == "closed"
    run(test, step_only)
    assert checks == [9]


# --- End to end: relay + real step_case on Postgres ----------------------------------------


def _world(factory: sessionmaker) -> int:
    with factory() as s:
        s.add(Tenant(id=T, name="Deraah"))
        s.flush()                                   # no relationship(): insert it first
        co = Company(tenant_id=T, name="Demo")
        s.add(co)
        s.flush()
        b = Branch(tenant_id=T, company_id=co.id, code="RYD-001", name="فرع")
        s.add(b)
        s.flush()
        s.add(Asset(tenant_id=T, branch_id=b.id, kind="balady", number="LIC-1",
                    expiry_date=riyadh_today() + timedelta(days=30), status="active"))
        # a valid civil-defense certificate: the dependency guard lets the robot run
        s.add(Asset(tenant_id=T, branch_id=b.id, kind="civil_defense", number="CD-1",
                    expiry_date=riyadh_today() + timedelta(days=365), status="active"))
        s.commit()
        [case] = open_due_cases(s)
        return case.id


def _steps(factory: sessionmaker, case_id: int) -> list[str]:
    with factory() as s:
        return [t.step.key for t in s.query(Task).filter_by(case_id=case_id).order_by(Task.id)]


async def _until(cond: Callable[[], bool]) -> None:
    while not await asyncio.to_thread(cond):
        await asyncio.sleep(0.5)


@pytest.fixture
def db(request: pytest.FixtureRequest, tmp_path) -> Iterator[Engine]:
    """Postgres when DATABASE_URL points at it (CI), else a file SQLite DB."""
    if os.getenv("DATABASE_URL", "").startswith("postgresql"):
        yield request.getfixturevalue("pg_engine")
        return
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'engine.db'}"))
    yield eng
    eng.dispose()


def test_the_relay_drives_a_case_through_its_steps(db: Engine, monkeypatch) -> None:
    monkeypatch.setenv("ENGINE_RELAY_SECONDS", "1")
    Base.metadata.create_all(db)
    factory = sessionmaker(bind=db)
    case_id = _world(factory)

    @activity.defn(name="agent_check")
    def approve(check: CheckInput) -> str:          # the agent, without an LLM: it passes
        with factory() as s:
            task = s.get(Task, check.task_id)
            agent_checks.pass_check(s, task, "تمام")
            s.commit()
        return "approved"

    async def test(client: Client, queue: str) -> None:
        stop = asyncio.Event()
        relay = asyncio.create_task(Relay(client, factory, queue).run(stop))
        try:
            await _until(lambda: _steps(factory, case_id)[-1:] == ["complete_documents"])
            with factory() as s:                    # the person finishes their step
                task = s.query(Task).filter_by(case_id=case_id, state="assigned").one()
                task.state = "done"
                emit(s, T, case_id, "task", {"task_id": task.id})
                s.commit()
            await _until(lambda: _steps(factory, case_id)[-1:] == ["submit_renewal"])
            with factory() as s:
                case = s.get(Case, case_id)
                key = s.get(Tenant, T).workflow_key       # new with each database
                assert case.temporal_workflow_id == f"case-{T}-{key}-{case_id}"
        finally:
            stop.set()
            await relay

    activities.use_sessions(factory)
    try:
        run(test, [activities.step_case, approve])
    finally:
        activities.use_sessions(None)
    assert _steps(factory, case_id) == ["check_requirements", "complete_documents",
                                        "submit_renewal"]
    with Session(db) as s:
        assert s.get(Case, case_id).state == "in_progress"
