"""The demo's happy path end to end (P2.6, integration): Temporal runs the case workflow
with the real activities (engine.step_case and the Renewal Agent on the scripted model),
the relay wakes it from case_events, and the demo driver plays the people and the robot
operator (the mock robot through the callback checks) until the case closes.

Postgres when DATABASE_URL points at it (CI), else a file SQLite DB; Temporal as in
tests/test_engine_temporal.py."""
import asyncio
import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import sessionmaker
from temporalio.worker import Worker

from app.db import Base, fix_sqlite_transactions
from app.models import Asset, Case, CaseEvent, Task
from app.services.cases import open_due_cases
from app.services.demo_driver import run_live
from app.services.seed import seed_base
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today
from tests.test_engine_temporal import temporal
from workflows import activities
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
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'demo.db'}"))
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


def _case(factory: sessionmaker) -> int:
    with factory() as s:
        seed_base(s, T, riyadh_today())
        for asset in s.scalars(select(Asset)):     # only BRD-006's Balady license is due
            if (asset.branch.code, asset.kind) != ("BRD-006", "balady"):
                asset.expiry_date = riyadh_today() + timedelta(days=400)
        s.commit()
        cases = open_due_cases(s, today=riyadh_today(), tenant_id=T)
        [case] = cases
        return case.id


def _drive(factory: sessionmaker, case_id: int) -> str:
    async def main() -> str:
        async with temporal() as client:
            queue, stop = f"demo-{uuid.uuid4().hex[:8]}", asyncio.Event()
            with ThreadPoolExecutor(4) as pool:
                async with Worker(client, task_queue=queue, workflows=[CaseWorkflow],
                                  activities=activities.ACTIVITIES, activity_executor=pool):
                    relay = asyncio.create_task(Relay(client, factory, queue).run(stop))
                    try:
                        return await asyncio.wait_for(asyncio.to_thread(
                            run_live, factory, T, case_id, timeout=TIMEOUT, poll=0.5),
                            TIMEOUT + 10)
                    finally:
                        stop.set()
                        await relay
    return asyncio.run(main())


def test_the_happy_path_closes_on_temporal(db: Engine, monkeypatch) -> None:
    monkeypatch.setenv("ENGINE_RELAY_SECONDS", "1")
    monkeypatch.setenv("AGENT_MODEL", "scripted")
    store = MemoryStorage()
    set_storage(store)
    factory = sessionmaker(bind=db)
    case_id = _case(factory)
    start = riyadh_today()                          # the run may cross Riyadh midnight
    activities.use_sessions(factory)
    try:
        assert _drive(factory, case_id) == "closed"
    finally:
        activities.use_sessions(None)
        set_storage(None)
    with factory() as s:
        case = s.get(Case, case_id)
        assert case.state == "closed"
        assert case.asset.expiry_date in {start + timedelta(days=365),
                                          riyadh_today() + timedelta(days=365)}
        tasks = s.scalars(select(Task).where(Task.case_id == case_id)).all()
        assert {t.state for t in tasks} == {"done"}
        events = s.scalars(select(CaseEvent).where(CaseEvent.case_id == case_id)
                           .order_by(CaseEvent.id)).all()
        seq = {t.id: t.step.seq for t in tasks if t.step.key != "nafath_approval"}
        first_seen: list[int] = []
        for e in events:
            tid = (e.payload_json or {}).get("task_id")
            if e.type == "task" and tid in seq and tid not in first_seen:
                first_seen.append(tid)
        assert [seq[t] for t in first_seen] == sorted(seq.values())   # step by step
        assert events[0].type == "case" and events[-1].type == "case"
        assert {"robot_run", "robot_step", "agent_step"} <= {e.type for e in events}
