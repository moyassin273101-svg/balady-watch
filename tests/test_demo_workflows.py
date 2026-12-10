"""A rebuilt demo database never meets the workflows of the old one (#51, note 3): case
workflow ids carry a key made with each database, an activity of a workflow that does not
run the case ends it without touching it, and demo-seed stops the old database's running
workflows (workflows/cleanup.py). No Temporal server here: ActivityEnvironment and fakes."""
import asyncio
import dataclasses
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import select
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import ActivityEnvironment

from app.models import Case, Task, Tenant
from app.services import case_feed
from app.services.demo import demo_seed, old_workflow_ids
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from workflows import activities, cleanup
from workflows.types import CaseInput, CheckInput


@pytest.fixture(autouse=True)
def storage() -> Iterator[None]:
    set_storage(MemoryStorage())
    yield
    set_storage(None)


def _seed(factory: Any) -> tuple[str, int, str]:
    with factory() as s:
        demo_seed(s)
    with factory() as s:
        case_id = s.scalars(select(Case.id).order_by(Case.id)).first()
        key = s.scalars(select(Tenant.workflow_key).where(Tenant.id == T)).one()
        return key, case_id, case_feed.workflow_id_of(s, T, case_id)


def test_each_seed_gives_the_same_case_a_new_workflow_id(session_factory) -> None:
    key1, case1, wid1 = _seed(session_factory)
    key2, case2, wid2 = _seed(session_factory)
    assert case1 == case2                                  # ids restart with the database
    assert key1 != key2 and wid1 != wid2
    assert wid2 == f"case-{T}-{key2}-{case2}"
    with session_factory() as s:
        assert case_feed.owns(s, T, case2, wid2)
        assert not case_feed.owns(s, T, case2, wid1)       # the old database's workflow
        assert not case_feed.owns(s, T, case2, f"case-{T}-{case2}")   # the old id format


def test_a_stored_workflow_id_is_kept(session_factory) -> None:
    _, case_id, _ = _seed(session_factory)
    with session_factory() as s:
        case_feed.set_workflow_id(s, T, case_id, "case-deraah-7")       # an existing case
        assert case_feed.workflow_id_of(s, T, case_id) == "case-deraah-7"
        assert case_feed.owns(s, T, case_id, "case-deraah-7")
        assert [c.workflow_id for c in case_feed.running_cases(s)
                if c.case_id == case_id] == ["case-deraah-7"]
        assert old_workflow_ids(s) == ["case-deraah-7"]


def _as_workflow(wid: str) -> ActivityEnvironment:
    env = ActivityEnvironment()
    env.info = dataclasses.replace(env.info, workflow_id=wid)
    return env


def test_a_workflow_of_a_wiped_database_ends_without_touching_the_case(
        session_factory, monkeypatch: pytest.MonkeyPatch) -> None:
    _, _, old = _seed(session_factory)
    _, case_id, new = _seed(session_factory)
    activities.use_sessions(session_factory)
    stepped: list[int] = []
    monkeypatch.setattr(activities.engine, "step_case",
                        lambda s, t, c: stepped.append(c))           # would move the case
    checked: list[int] = []
    monkeypatch.setattr(activities, "run_check",
                        lambda s, task_id, **k: checked.append(task_id))
    try:
        result = _as_workflow(old).run(activities.step_case, CaseInput(T, case_id))
        assert result.action == "closed" and stepped == []
        with session_factory() as s:
            task_id = s.scalars(select(Task.id).where(Task.case_id == case_id)).first()
        assert _as_workflow(old).run(activities.agent_check, CheckInput(T, task_id)) is None
        assert checked == []
        _as_workflow(new).run(activities.agent_check, CheckInput(T, task_id))
        assert checked == [task_id]                      # the case's own workflow checks
    finally:
        activities.use_sessions(None)


class _Handle:
    def __init__(self, client: "_Client", wid: str) -> None:
        self.client, self.wid = client, wid

    async def describe(self) -> Any:
        if self.wid not in self.client.status:
            raise RPCError("not found", RPCStatusCode.NOT_FOUND, b"")
        return dataclasses.make_dataclass("D", ["status"])(self.client.status[self.wid])

    async def terminate(self, reason: str) -> None:
        self.client.terminated.append((self.wid, reason))


class _Client:
    def __init__(self, status: dict[str, WorkflowExecutionStatus]) -> None:
        self.status, self.terminated = status, []

    def get_workflow_handle(self, wid: str) -> _Handle:
        return _Handle(self, wid)


def test_only_the_running_workflows_of_the_list_are_terminated() -> None:
    client = _Client({"a": WorkflowExecutionStatus.RUNNING,
                      "b": WorkflowExecutionStatus.COMPLETED})
    done = asyncio.run(cleanup.terminate(client, ["a", "b", "never-started"]))  # type: ignore[arg-type]
    assert done == 1 and client.terminated == [("a", cleanup.REASON)]


def test_stop_is_none_when_temporal_cannot_be_reached() -> None:
    async def down() -> Any:
        raise RuntimeError("Failed client connect")
    assert cleanup.stop_case_workflows(["a"], connect=down) is None
    assert cleanup.stop_case_workflows([], connect=down) == 0      # nothing to stop


def test_stop_terminates_through_the_client() -> None:
    client = _Client({"a": WorkflowExecutionStatus.RUNNING})

    async def connect() -> Any:
        return client
    assert cleanup.stop_case_workflows(["a"], connect=connect) == 1
