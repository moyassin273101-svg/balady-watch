"""The API request id, carried through Temporal as a header (docs/DECISIONS.md "Logging").

The relay sends a case's `changed` signal (or its signal-with-start) inside
`outgoing_request_id(<the newest event's request id>)`; the client side of RequestIdInterceptor
puts it in the header `bw-request-id`. On the worker, the workflow side remembers it per run
(for the workflow's own log lines, app.log_context) and copies it onto every activity it
schedules; the activity side makes it the activity's log fields, with the workflow id and the
activity type. Headers are not workflow state: no workflow code reads them and replay ignores
them, so workflows already running are not affected.
"""
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from temporalio import activity, client, converter, worker, workflow
from temporalio.api.common.v1 import Payload

from app import log_context

HEADER = "bw-request-id"
_outgoing: ContextVar[str] = ContextVar("bw_outgoing_request_id", default="")


@contextmanager
def outgoing_request_id(request_id: str) -> Iterator[None]:
    """Client calls made inside carry `request_id` (nothing when it is empty or malformed)."""
    token = _outgoing.set(request_id if log_context.valid_request_id(request_id) else "")
    try:
        yield
    finally:
        _outgoing.reset(token)


def _payload(request_id: str) -> Payload:
    return converter.default().payload_converter.to_payloads([request_id])[0]


def read_header(headers: Mapping[str, Payload]) -> str:
    """The request id in `headers`, or "" (missing or malformed)."""
    payload = headers.get(HEADER)
    if payload is None:
        return ""
    try:
        value = converter.default().payload_converter.from_payloads([payload])[0]
    except Exception:  # noqa: BLE001 - a foreign header must not break the call
        return ""
    return value if log_context.valid_request_id(value) else ""


def with_header(headers: Mapping[str, Payload], request_id: str) -> Mapping[str, Payload]:
    return {**headers, HEADER: _payload(request_id)} if request_id else headers


class _ClientOutbound(client.OutboundInterceptor):
    async def start_workflow(self, input: client.StartWorkflowInput) -> Any:
        input.headers = with_header(input.headers, _outgoing.get())
        return await super().start_workflow(input)

    async def signal_workflow(self, input: client.SignalWorkflowInput) -> None:
        input.headers = with_header(input.headers, _outgoing.get())
        await super().signal_workflow(input)


class _ActivityInbound(worker.ActivityInboundInterceptor):
    async def execute_activity(self, input: worker.ExecuteActivityInput) -> Any:
        info = activity.info()
        token = log_context.start(request_id=read_header(input.headers) or None,
                                  workflow_id=info.workflow_id, activity=info.activity_type)
        try:
            return await super().execute_activity(input)
        finally:
            log_context.end(token)


class _WorkflowOutbound(worker.WorkflowOutboundInterceptor):
    def __init__(self, next: worker.WorkflowOutboundInterceptor,
                 inbound: "_WorkflowInbound") -> None:
        super().__init__(next)
        self._inbound = inbound

    def start_activity(self, input: worker.StartActivityInput) -> workflow.ActivityHandle[Any]:
        input.headers = with_header(input.headers, self._inbound.request_id)
        return super().start_activity(input)


class _WorkflowInbound(worker.WorkflowInboundInterceptor):
    request_id = ""

    def init(self, outbound: worker.WorkflowOutboundInterceptor) -> None:
        super().init(_WorkflowOutbound(outbound, self))

    def _take(self, headers: Mapping[str, Payload]) -> None:
        request_id = read_header(headers)
        if request_id:
            self.request_id = request_id
            if workflow.in_workflow():
                log_context.remember_workflow_request(workflow.info().run_id, request_id)

    async def execute_workflow(self, input: worker.ExecuteWorkflowInput) -> Any:
        self._take(input.headers)
        return await super().execute_workflow(input)

    async def handle_signal(self, input: worker.HandleSignalInput) -> None:
        self._take(input.headers)
        await super().handle_signal(input)


class RequestIdInterceptor(client.Interceptor, worker.Interceptor):
    """Pass to Client.connect(interceptors=[...]): the client and its workers both use it."""

    def intercept_client(self, next: client.OutboundInterceptor) -> client.OutboundInterceptor:
        return _ClientOutbound(next)

    def intercept_activity(
            self, next: worker.ActivityInboundInterceptor) -> worker.ActivityInboundInterceptor:
        return _ActivityInbound(next)

    def workflow_interceptor_class(
            self, input: worker.WorkflowInterceptorClassInput,
    ) -> type[worker.WorkflowInboundInterceptor]:
        return _WorkflowInbound
