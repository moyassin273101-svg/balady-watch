"""The API request id through the outbox and Temporal (workflows/context.py).

API request -> case_events.request_id -> the relay's signal header -> the workflow (its log
lines) -> the header of every activity it schedules -> the activity's log fields.
"""
import asyncio
import io
import json
import logging
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.orm import Session
from temporalio import client, worker

from app import log_context
from app.logging_setup import configure_logging
from app.models import Case
from app.services import case_feed, events
from tests.test_engine import case  # noqa: F401 - fixture
from workflows import context
from workflows.context import HEADER, outgoing_request_id, read_header, with_header

RID = "req-0123456789abcdef"


def test_an_event_keeps_the_request_that_wrote_it(session: Session, case: Case) -> None:  # noqa: F811
    token = log_context.start(request_id=RID)
    try:
        written = events.emit(session, case.tenant_id, case.id, "case")
    finally:
        log_context.end(token)
    outside = events.emit(session, case.tenant_id, case.id, "case")
    session.commit()
    assert (written.request_id, outside.request_id) == (RID, None)


def test_the_feed_gives_each_case_its_newest_request_id(session: Session,
                                                        case: Case) -> None:  # noqa: F811
    start = case_feed.last_event_id(session)
    for rid in ("req-older-00000001", RID):
        token = log_context.start(request_id=rid)
        events.emit(session, case.tenant_id, case.id, "case")
        log_context.end(token)
    session.commit()
    (changed,) = case_feed.changed_since(session, start).cases
    assert changed.request_id == RID


class _Next:
    """The next interceptor in the chain: records what it was given."""

    def __init__(self) -> None:
        self.inputs: list[Any] = []
        self.seen_request_id: str | None = None

    async def signal_workflow(self, input: Any) -> None:
        self.inputs.append(input)

    async def start_workflow(self, input: Any) -> None:
        self.inputs.append(input)

    async def execute_activity(self, input: Any) -> str:
        self.seen_request_id = log_context.request_id()
        logging.getLogger("balady_watch.engine").info("activity ran")
        return "ok"

    def start_activity(self, input: Any) -> Any:
        self.inputs.append(input)
        return None


def _signal_input() -> client.SignalWorkflowInput:
    return client.SignalWorkflowInput(id="case-x", run_id=None, signal="changed", args=[],
                                      headers={}, rpc_metadata={}, rpc_timeout=None)


@pytest.mark.parametrize(("rid", "sent"), [(RID, RID), ("", ""), ("bad id!", "")])
def test_the_relay_signal_carries_the_request_id(rid: str, sent: str) -> None:
    nxt = _Next()
    outbound = context._ClientOutbound(nxt)  # type: ignore[arg-type]
    with outgoing_request_id(rid):
        asyncio.run(outbound.signal_workflow(_signal_input()))
    assert read_header(nxt.inputs[0].headers) == sent
    assert (HEADER in nxt.inputs[0].headers) == bool(sent)


def test_the_workflow_copies_it_onto_the_activities_it_schedules() -> None:
    inbound = context._WorkflowInbound(SimpleNamespace())  # type: ignore[arg-type]
    nxt = _Next()
    outbound = context._WorkflowOutbound(nxt, inbound)  # type: ignore[arg-type]
    inbound._take(with_header({}, RID))           # a signal with the header
    outbound.start_activity(SimpleNamespace(headers={}))  # type: ignore[arg-type]
    assert read_header(nxt.inputs[0].headers) == RID


def test_the_activity_logs_with_the_request_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "json")
    out = io.StringIO()
    handler = configure_logging(out)
    monkeypatch.setattr(context.activity, "info", lambda: SimpleNamespace(
        workflow_id="case-deraah-k-7", activity_type="step_case"))
    nxt = _Next()
    inbound = context._ActivityInbound(nxt)  # type: ignore[arg-type]
    try:
        result = asyncio.run(inbound.execute_activity(
            worker.ExecuteActivityInput(fn=lambda: None, args=[], executor=None,
                                        headers=with_header({}, RID))))
    finally:
        logging.getLogger().removeHandler(handler)
    assert result == "ok" and nxt.seen_request_id == RID
    line = json.loads(out.getvalue().splitlines()[-1])
    assert (line["request_id"], line["workflow_id"], line["activity"]) == (
        RID, "case-deraah-k-7", "step_case")
    assert log_context.request_id() is None        # nothing leaks past the activity


def test_workflow_log_lines_find_their_request_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "json")
    out = io.StringIO()
    handler = configure_logging(out)
    log_context.remember_workflow_request("run-42", RID)
    try:
        logging.getLogger("temporalio.workflow").warning(
            "agent check failed", extra={"temporal_workflow": {"workflow_id": "case-x",
                                                               "run_id": "run-42"}})
    finally:
        logging.getLogger().removeHandler(handler)
    line = json.loads(out.getvalue().splitlines()[-1])
    assert (line["request_id"], line["workflow_id"]) == (RID, "case-x")


def test_a_foreign_or_broken_header_is_ignored() -> None:
    assert read_header({}) == ""
    assert read_header(with_header({}, "x")) == ""             # too short to be an id
    assert read_header({HEADER: context._payload("a b c d e f g h")}) == ""
