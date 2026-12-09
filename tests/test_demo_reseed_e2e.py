"""demo-seed twice in a row, then the demo's happy path closes (#51, note 3; integration).

Temporal is a throwaway dev server from the SDK (tests/test_engine_temporal.temporal, as in
CI), or TEMPORAL_TEST_ADDRESS; the worker uses its own random task queue either way, so a
shared Temporal (another demo running) is never served or touched. The database is the one
tests/test_demo_e2e.py uses (Postgres in CI), else a file SQLite DB that waits up to 30 s
for a lock: the old workflows' activities still write while the second seed's checks read.

1. seed, and let the relay start the case workflows (some keep running, waiting for people);
2. seed again the way `python cli.py demo-seed` does: the checks, then terminate the old
   database's running workflows, then the wipe;
3. the live case (RYD-003) runs on Temporal with the demo's people until it closes."""
import asyncio
import os
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import sessionmaker
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.worker import Worker

from app.db import Base, fix_sqlite_transactions
from app.models import Case
from app.services import case_feed
from app.services.demo import LIVE_BRANCH, check_seed, demo_seed, old_workflow_ids
from app.services.demo_driver import case_of_branch, run_live
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.test_engine_temporal import temporal
from workflows import activities, cleanup
from workflows.case import CaseWorkflow
from workflows.relay import Relay

pytestmark = pytest.mark.integration
TIMEOUT = 240


@pytest.fixture
def db(request: pytest.FixtureRequest, tmp_path) -> Iterator[Engine]:
    if os.getenv("DATABASE_URL", "").startswith("postgresql"):
        eng = request.getfixturevalue("pg_engine")      # an empty throwaway database
        Base.metadata.create_all(eng)
        yield eng
        return
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'reseed.db'}",
                                                connect_args={"timeout": 30}))
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


def _seed(factory: sessionmaker) -> None:
    with factory() as s:
        demo_seed(s)


def _stored(factory: sessionmaker) -> tuple[int, list[str]]:
    with factory() as s:
        running = len(case_feed.running_cases(s))
        return running, old_workflow_ids(s)


async def _statuses(client: Client, ids: list[str]) -> list[WorkflowExecutionStatus]:
    return [(await client.get_workflow_handle(w).describe()).status for w in ids]


async def _relay_until_started(client: Client, factory: sessionmaker, queue: str) -> list[str]:
    stop = asyncio.Event()
    relay = asyncio.create_task(Relay(client, factory, queue).run(stop))
    deadline = time.monotonic() + 60
    try:
        while time.monotonic() < deadline:
            running, ids = await asyncio.to_thread(_stored, factory)
            if running and len(ids) >= running:
                return ids
            await asyncio.sleep(0.5)
        raise AssertionError("the relay did not start the case workflows")
    finally:
        stop.set()
        await relay


async def _scenario(client: Client, factory: sessionmaker, queue: str) -> str:
    await asyncio.to_thread(_seed, factory)
    old = await _relay_until_started(client, factory, queue)
    assert WorkflowExecutionStatus.RUNNING in await _statuses(client, old)

    def checks() -> list[str]:
        with factory() as s:
            check_seed(s)
            return old_workflow_ids(s)
    assert sorted(await asyncio.to_thread(checks)) == sorted(old)
    assert await cleanup.terminate(client, old) >= 1
    await asyncio.to_thread(_seed, factory)
    assert WorkflowExecutionStatus.RUNNING not in await _statuses(client, old)

    with factory() as s:
        case_id = case_of_branch(s, T, LIVE_BRANCH[0])
        assert case_id is not None
        new_wid = case_feed.workflow_id_of(s, T, case_id)
    assert new_wid not in old
    stop = asyncio.Event()
    relay = asyncio.create_task(Relay(client, factory, queue).run(stop))
    try:
        return await asyncio.wait_for(asyncio.to_thread(
            run_live, factory, T, case_id, timeout=TIMEOUT, poll=0.5), TIMEOUT + 10)
    finally:
        stop.set()
        await relay


def test_seeding_twice_then_the_happy_path_closes(db: Engine,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("ENGINE_RELAY_SECONDS", "1")
    monkeypatch.setenv("AGENT_MODEL", "scripted")
    set_storage(MemoryStorage())
    factory = sessionmaker(bind=db)
    activities.use_sessions(factory)

    async def main() -> str:
        async with temporal() as client:
            queue = f"reseed-{uuid.uuid4().hex[:8]}"
            with ThreadPoolExecutor(4) as pool:
                async with Worker(client, task_queue=queue, workflows=[CaseWorkflow],
                                  activities=activities.ACTIVITIES, activity_executor=pool):
                    return await _scenario(client, factory, queue)
    try:
        assert asyncio.run(main()) == "closed"
    finally:
        activities.use_sessions(None)
        set_storage(None)
    with factory() as s:
        case = s.scalars(select(Case).where(Case.id == case_of_branch(s, T, LIVE_BRANCH[0]))
                         ).one()
        assert case.state == "closed"
        assert case.temporal_workflow_id == case_feed.workflow_id_of(s, T, case.id)
