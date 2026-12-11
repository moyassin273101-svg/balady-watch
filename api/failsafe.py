"""Rule 9 (AGENTS.md "Security non-negotiables"): the API never shows a stack trace.

An exception no handler caught becomes a 500 in the ErrorOut shape: one generic Arabic
message and a request id the user can quote to support. The traceback goes to the server log
only, with secrets redacted (credentials in URLs, bearer tokens, JWTs, the values of
secret environment variables). It is logged as one message, never via exc_info, so no other
formatter prints an unredacted copy.

The interactive docs (/docs, /redoc, /openapi.json) are off in production unless API_DOCS=on
(docs/SECURITY.md); web/ uses the committed openapi.json, not the live endpoint.
"""
import json
import logging
import os
import re
import traceback
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from app.runtime import is_production

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

log = logging.getLogger("balady_watch.api.errors")

INTERNAL_ERROR = "حدث خطأ غير متوقع في الخادم. يُرجى المحاولة لاحقًا، وإن تكرر الخطأ فأبلغ " \
                 "مسؤول النظام برقم الطلب."
REQUEST_ID_HEADER = "X-Request-ID"
_INCOMING_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SECRET_NAME = re.compile(r"KEY|SECRET|PASSWORD|TOKEN|DSN|DATABASE_URL", re.IGNORECASE)
_URL_CREDENTIALS = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@",
                              re.IGNORECASE)
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")   # any JWT, header first


def redact(text: str) -> str:
    """Remove secrets from a technical text (a traceback) before it is logged."""
    for name, value in os.environ.items():
        if _SECRET_NAME.search(name) and len(value) >= 6:
            text = text.replace(value, "***")
    text = _URL_CREDENTIALS.sub(r"\g<scheme>***:***@", text)
    return _JWT.sub("***", _BEARER.sub(r"\1***", text))


def request_id(scope: Scope) -> str:
    """The id api-hardening's middleware put in the scope, a well-formed incoming
    X-Request-ID, or a new one."""
    state = scope.get("state") or {}
    if isinstance(state, dict) and state.get("request_id"):
        return str(state["request_id"])
    for key, value in scope.get("headers") or ():
        if key.lower() == REQUEST_ID_HEADER.lower().encode():
            incoming = value.decode("latin-1")
            if _INCOMING_ID.match(incoming):
                return incoming
    return uuid.uuid4().hex


class InternalErrorMiddleware:
    """Outside the routes and inside CORS (so the browser can read the 500)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def _send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, _send)
        except Exception as error:  # noqa: BLE001 - the last line of defence, by design
            rid = request_id(scope)
            trace = "".join(traceback.format_exception(error))
            log.error("unhandled error request_id=%s %s %s\n%s", rid, scope.get("method"),
                      scope.get("path"), redact(trace))
            if not started:                  # a stream that already began just closes
                await _internal_error(send, rid)


async def _internal_error(send: Send, rid: str) -> None:
    body = json.dumps({"detail": INTERNAL_ERROR, "request_id": rid},
                      ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": 500,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                            (REQUEST_ID_HEADER.lower().encode(), rid.encode())]})
    await send({"type": "http.response.body", "body": body})


def docs_urls() -> dict[str, str | None]:
    """FastAPI's docs/openapi URLs: off in production unless API_DOCS=on."""
    if is_production() and os.getenv("API_DOCS", "").strip().lower() != "on":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
