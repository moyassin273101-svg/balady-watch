"""The fields every log line of a request (or a Temporal activity) carries: request_id,
tenant_id, the internal user id (never the email), run_id, workflow_id, activity.

One mutable dict per request in a ContextVar. FastAPI runs sync dependencies and handlers
in worker threads with a copy of the context; the copy points at the same dict, so
get_principal can add the user there and the request middleware still sees it.

Temporal workflows log through the SDK's logger, outside any request: the worker's
interceptor (workflows/context.py) remembers the request id per workflow run here, and the
log filter (app/logging_setup.py) looks it up by run id.
"""
import re
import uuid
from collections import OrderedDict
from contextvars import ContextVar, Token
from threading import Lock
from typing import Any

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_fields: ContextVar[dict[str, Any] | None] = ContextVar("bw_log_fields", default=None)

_MAX_RUNS = 10_000
_runs: OrderedDict[str, str] = OrderedDict()
_runs_lock = Lock()


def valid_request_id(value: object) -> bool:
    """A request id we accept from a caller (or a Temporal header): 8-64 safe characters."""
    return isinstance(value, str) and bool(_REQUEST_ID.match(value))


def new_request_id() -> str:
    return uuid.uuid4().hex


def start(**fields: Any) -> Token[dict[str, Any] | None]:
    """A fresh set of fields for this request or activity; end() with the token."""
    return _fields.set({k: v for k, v in fields.items() if v is not None})


def end(token: Token[dict[str, Any] | None]) -> None:
    _fields.reset(token)


def bind(**fields: Any) -> None:
    """Add fields to the current request's set (a new set when there is none)."""
    current_fields = _fields.get()
    if current_fields is None:
        current_fields = {}
        _fields.set(current_fields)
    current_fields.update({k: v for k, v in fields.items() if v is not None})


def current() -> dict[str, Any]:
    return dict(_fields.get() or {})


def request_id() -> str | None:
    value = (_fields.get() or {}).get("request_id")
    return value if isinstance(value, str) else None


def remember_workflow_request(run_id: str, request_id_: str) -> None:
    """The request id that last woke a workflow run (bounded: oldest runs dropped)."""
    with _runs_lock:
        _runs[run_id] = request_id_
        _runs.move_to_end(run_id)
        while len(_runs) > _MAX_RUNS:
            _runs.popitem(last=False)


def workflow_request_id(run_id: str) -> str | None:
    with _runs_lock:
        return _runs.get(run_id)
