"""The step engine (P2.4, app.services.engine) and the parts of the Temporal engine that need
no Temporal server: the activities, the case_events feed and the relay (fake client)."""
import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from app.models import AgentStep, Case, CaseEvent, RobotRun
from app.services import case_feed, engine
from app.services.agent_checks import CheckError
from app.services.agent_steps import record_agent_step
from app.services.cases import open_due_cases
from app.services.events import emit
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T
from workflows import activities
from workflows.relay import Relay
from workflows.types import CaseInput, CheckInput, StepResult

from .conftest import TODAY
from .steps import task_at, task_keys
from .test_cases import _asset

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

NOW = datetime(2026, 1, 1, 9, 0)
OFFICER = "officer@deraah.test"
MANAGER = "licensing.manager@deraah.test"


@pytest.fixture
def case(session: Session, branch, grant) -> Case:
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    grant(MANAGER, "licensing_manager")
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    _asset(session, branch.id, "civil_defense", 400, number="CD-1")   # the submission guard
    [c] = open_due_cases(session, today=TODAY)
    return c


def finish(session: Session, case: Case, *keys: str) -> None:
    """Mark the open tasks of these steps done (what the agent or a person would do)."""
    for t in case.tasks:
        if t.step.key in keys:
            t.state = "done"
    session.commit()


def step(session: Session, case: Case, at: datetime = NOW) -> engine.Next:
    return engine.step_case(session, T, case.id, at)


# --- Moving from step to step ----------------------------------------------------------------


def test_a_new_case_asks_for_the_agent_check_of_its_first_step(session: Session,
                                                               case: Case) -> None:
    nxt = step(session, case)
    assert nxt == engine.Next("check", task_at(case, "check_requirements").id)
    assert task_keys(case) == ["check_requirements"]


def test_a_done_step_starts_the_next_one_assigned_with_its_sla(session: Session,
                                                               case: Case) -> None:
    finish(session, case, "check_requirements")
    nxt = step(session, case)
    task = task_at(case, "complete_documents")
    assert task_keys(case) == ["check_requirements", "complete_documents"]
    assert nxt == engine.Next("wait", task.id, int(2.5 * 24 * 3600) + 1)   # 50% reminder
    assert task.state == "assigned" and task.assignee.email == OFFICER
    assert task.due_at == NOW + timedelta(days=5) and case.state == "waiting_human"
    events = session.query(CaseEvent).filter_by(case_id=case.id, type="task").all()
    assert any(e.payload_json == {"task_id": task.id} for e in events)
    assert step(session, case) == nxt and len(case.tasks) == 2        # idempotent


def test_a_robot_step_waits_for_its_operator(session: Session, case: Case) -> None:
    finish(session, case, "check_requirements")
    step(session, case)
    finish(session, case, "complete_documents")
    nxt = step(session, case)
    assert task_keys(case)[-1] == "submit_renewal"           # the newest task
    task = task_at(case, "submit_renewal")
    assert (task.step.key, task.state, task.assignee_id) == ("submit_renewal", "pending", None)
    assert nxt.action == "wait" and case.state == "in_progress"


def test_a_robot_run_in_progress_holds_the_check(session: Session, case: Case) -> None:
    ensure_robot_setup(session, T)
    first = task_at(case, "check_requirements")
    run = RobotRun(tenant_id=T, case_id=case.id, task_id=first.id, robot_definition_id=1,
                   portal_account_id=1, action="verify_payment", mode="attended",
                   provider="mock", status="queued")
    session.add(run)
    session.commit()
    assert step(session, case).action == "wait"
    run.status = "done"
    session.commit()
    assert step(session, case).action == "check"


def test_the_last_step_done_closes_the_case(session: Session, case: Case) -> None:
    for s in sorted(case.template.steps, key=lambda s: s.seq):
        assert step(session, case).action in ("check", "wait")
        finish(session, case, s.key)
    assert step(session, case) == engine.Next("closed")
    assert (case.state, case.closed_at) == ("closed", NOW)
    assert len(case.tasks) == len(case.template.steps)
    assert step(session, case) == engine.Next("closed")


def test_a_cancelled_case_is_left_alone(session: Session, case: Case) -> None:
    case.state = "cancelled"
    session.commit()
    assert step(session, case) == engine.Next("closed") and len(case.tasks) == 1


# --- What the agent rejected goes to a person ----------------------------------------------


def test_a_rejected_agent_check_goes_to_the_branch_officer(session: Session,
                                                           case: Case) -> None:
    task = task_at(case, "check_requirements")
    task.state, task.check_result = "rejected", {"ok": False, "reason": "الدفاع المدني منتهي"}
    session.commit()
    assert step(session, case) == engine.Next("wait", task.id)
    assert (task.state, task.assignee.email) == ("assigned", OFFICER)
    assert task.check_result["handoff"] is True and "الدفاع المدني منتهي" in \
        task.check_result["reason"]
    [row] = session.query(AgentStep).filter_by(task_id=task.id).all()
    assert (row.tool, row.decision) == ("workflow", "handoff_human")
    step(session, case)
    assert session.query(AgentStep).filter_by(task_id=task.id).count() == 1


def test_a_rejected_robot_work_goes_to_the_licensing_manager(session: Session,
                                                             case: Case) -> None:
    finish(session, case, "check_requirements")
    step(session, case)
    finish(session, case, "complete_documents")
    step(session, case)
    task = task_at(case, "submit_renewal")
    task.state, task.check_result = "rejected", {"ok": False, "reason": "رقم الطلب ناقص"}
    session.commit()
    step(session, case)
    assert (task.state, task.assignee.email) == ("escalated", MANAGER)


def test_after_a_model_failure_the_check_waits_before_trying_again(session: Session,
                                                                   case: Case) -> None:
    task = task_at(case, "check_requirements")
    record_agent_step(session, T, case.id, tool="verdict", summary_ar="فشل", decision="retry",
                      confidence=0.0, task_id=task.id, output_json={"error": "ModelHTTPError"},
                      at=NOW - timedelta(minutes=1))
    nxt = step(session, case)
    assert (nxt.action, nxt.task_id) == ("wait", task.id)
    assert 230 <= nxt.wait_seconds <= 241
    assert step(session, case, NOW + timedelta(minutes=5)).action == "check"


# --- Activities (called directly: no Temporal server) --------------------------------------


@pytest.fixture
def on_test_db(session_factory) -> Iterator[None]:
    activities.use_sessions(session_factory)
    yield
    activities.use_sessions(None)


def test_the_step_activity_returns_the_engine_answer(session: Session, case: Case,
                                                     on_test_db) -> None:
    assert activities.step_case(CaseInput(T, case.id)) == StepResult(
        "check", task_at(case, "check_requirements").id, None)


def test_the_check_activity_returns_the_decision_or_none(monkeypatch: pytest.MonkeyPatch,
                                                         on_test_db) -> None:
    class Outcome:
        decision = "approved"

    calls: list[tuple[int, str]] = []

    def fake(session: Session, task_id: int, *, tenant_id: str) -> Outcome:
        calls.append((task_id, tenant_id))
        if task_id == 2:
            raise CheckError("هذه المهمة لا تنتظر تحققًا")
        return Outcome()

    monkeypatch.setattr(activities, "run_check", fake)
    assert activities.agent_check(CheckInput(T, 1)) == "approved"
    assert activities.agent_check(CheckInput(T, 2)) is None
    assert calls == [(1, T), (2, T)]


# --- The case_events feed and the relay ----------------------------------------------------


def test_the_feed_lists_each_changed_case_once_with_its_state(session: Session,
                                                              case: Case) -> None:
    start = case_feed.last_event_id(session)
    finish(session, case, "check_requirements")
    step(session, case)
    batch = case_feed.changed_since(session, start)
    assert batch.cursor == case_feed.last_event_id(session) > start
    assert batch.cases == [case_feed.ChangedCase(T, case.id, True, wid_of(session, case.id))]
    assert case_feed.changed_since(session, batch.cursor) == case_feed.Batch(
        batch.cursor, {}, [])
    # Written below the cursor but recently: read again, unless already handled.
    late = case_feed.changed_since(session, batch.cursor, NOW - timedelta(days=9999))
    assert late.cases == batch.cases and late.cursor == batch.cursor
    assert case_feed.changed_since(session, batch.cursor, NOW - timedelta(days=9999),
                                   skip=set(late.events)).cases == []
    assert case_feed.running_cases(session) == [case_feed.ChangedCase(T, case.id, True, wid_of(session, case.id))]
    case_feed.set_workflow_id(session, T, case.id, "case-x")
    case_feed.set_workflow_id(session, T, case.id, "case-y")
    session.refresh(case)
    assert case.temporal_workflow_id == "case-x"


def test_a_failing_case_does_not_cost_the_others_their_signal(
        session: Session, session_factory, branch, case: Case) -> None:
    _asset(session, branch.id, "balady", 40, number="LIC-2")
    [other] = open_due_cases(session, today=TODAY)
    client = FakeClient()
    client.already.add(wid_of(session, case.id))
    relay = Relay(client, session_factory)               # type: ignore[arg-type]
    asyncio.run(relay.start())
    assert client.calls == [("start+changed", wid_of(session, other.id))]


def test_a_failed_workflow_id_write_does_not_stop_the_relay(
        session: Session, session_factory, case: Case, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: Any) -> None:
        raise RuntimeError("db down")
    monkeypatch.setattr(case_feed, "set_workflow_id", broken)
    client = FakeClient()
    relay = Relay(client, session_factory)               # type: ignore[arg-type]
    asyncio.run(relay.start())
    assert client.calls == [("start+changed", wid_of(session, case.id))]
    assert relay.known == set()                          # stored at the next signal


def test_a_temporal_outage_keeps_the_cursor_for_the_next_poll(
        session: Session, session_factory, case: Case) -> None:
    client = FakeClient()
    relay = Relay(client, session_factory)               # type: ignore[arg-type]
    asyncio.run(relay.start())
    before = relay.cursor
    emit(session, T, case.id, "case")
    session.commit()
    client.down = True
    with pytest.raises(RPCError):
        asyncio.run(relay.poll_once())
    assert relay.cursor == before
    client.down = False
    assert asyncio.run(relay.poll_once()) == 1 and relay.cursor > before
    assert asyncio.run(relay.poll_once()) == 0            # the look-back does not repeat it


def wid_of(session: Session, case_id: int) -> str:
    wid = case_feed.workflow_id_of(session, T, case_id)
    assert wid is not None
    return wid


class FakeHandle:
    def __init__(self, client: "FakeClient", wid: str) -> None:
        self.client, self.wid = client, wid

    async def signal(self, *_: Any) -> None:
        if self.wid in self.client.gone:
            raise RPCError("not found", RPCStatusCode.NOT_FOUND, b"")
        self.client.calls.append(("signal", self.wid))


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.gone: set[str] = set()
        self.already: set[str] = set()
        self.down = False

    async def start_workflow(self, *_: Any, id: str, start_signal: str, **__: Any) -> None:
        if self.down:
            raise RPCError("unavailable", RPCStatusCode.UNAVAILABLE, b"")
        if id in self.already:
            raise WorkflowAlreadyStartedError(id, "CaseWorkflow")
        self.calls.append((f"start+{start_signal}", id))

    def get_workflow_handle(self, wid: str) -> FakeHandle:
        return FakeHandle(self, wid)


def test_the_relay_starts_running_cases_and_only_signals_closed_ones(
        session: Session, session_factory, case: Case) -> None:
    client = FakeClient()
    relay = Relay(client, session_factory)               # type: ignore[arg-type]
    wid = wid_of(session, case.id)
    asyncio.run(relay.start())
    assert client.calls == [("start+changed", wid)]
    session.refresh(case)
    assert case.temporal_workflow_id == wid
    assert asyncio.run(relay.poll_once()) == 0                  # nothing new
    case.state = "closed"
    emit(session, T, case.id, "case")
    session.commit()
    client.gone.add(wid)                                 # its workflow already ended
    assert asyncio.run(relay.poll_once()) == 1
    assert client.calls == [("start+changed", wid)]      # no restart for a closed case
