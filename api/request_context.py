"""Request ids and the access log line (docs/DECISIONS.md "Logging").

Every request gets an id: the caller's X-Request-ID when it is 8-64 safe characters, else a
new one. It is put in the ASGI state (the 500 handler of api/failsafe.py answers with it),
in the log fields of the request (app.log_context), on the response (X-Request-ID) and on
every case event the request writes (case_events.request_id, then Temporal headers).

At the end, one access line: method, route template (not the path with its values, never
the query string), status and duration, plus the tenant and internal user id that
get_principal added.
"""
import logging
import time
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from fastapi import Request

from app import log_context
from app.log_context import REQUEST_ID_HEADER, new_request_id, valid_request_id

from .versioning import API_V1

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

access = logging.getLogger("balady_watch.access")
_HEADER = REQUEST_ID_HEADER.lower().encode()


def incoming_request_id(scope: Scope) -> str | None:
    for key, value in scope.get("headers") or ():
        if key.lower() == _HEADER:
            incoming = value.decode("latin-1")
            return incoming if valid_request_id(incoming) else None
    return None


def route_template(scope: Scope) -> str | None:
    """The matched route's template, with /api/v1 when the request used it."""
    path_format = getattr(scope.get("route"), "path_format", None)
    if not path_format:
        return None
    versioned = str(scope.get("path", "")).startswith(API_V1 + "/")
    return f"{API_V1}{path_format}" if versioned and not path_format.startswith(API_V1) \
        else path_format


class RequestContextMiddleware:
    """Outside the 500 handler, so its log line and its response carry the same id."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = incoming_request_id(scope) or new_request_id()
        state = scope.setdefault("state", {})
        state["request_id"] = rid
        token = log_context.start(request_id=rid, method=scope.get("method"))
        status, started = 500, time.perf_counter()

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                if not any(k.lower() == _HEADER for k, _ in headers):
                    headers.append((_HEADER, rid.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            access.info("request", extra={
                "route": route_template(scope), "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1)})
            log_context.end(token)


def bind_run_id(request: Request) -> None:
    """Dependency for the robot routes: their log lines name the run."""
    run_id = request.path_params.get("run_id")
    if run_id is not None:
        log_context.bind(run_id=str(run_id))
