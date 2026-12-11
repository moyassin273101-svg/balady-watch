"""Request body caps for the endpoints that have no Keycloak token (robot callbacks, the tab
beacon). FastAPI reads a multipart body before the handler checks the run token, so an
anonymous caller could otherwise send any size. The cap applies before anything is parsed:
on Content-Length when sent, and on the streamed bytes otherwise (chunked bodies)."""
import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

KB, MB = 1024, 1024 * 1024
# A screenshot (5 MB) or a PDF (10 MB) plus the multipart envelope and the step meta.
CALLBACK_CAP = 11 * MB
ABANDON_CAP = 1 * KB
# Each path also under /api/v1 (api/versioning.py): the alias and the versioned route share
# the handler, so they share the cap.
_CALLBACK = re.compile(r"^(/api/v1)?/rpa/runs/\d+/(steps|files|result)$")
_ABANDON = re.compile(r"^(/api/v1)?/robot-runs/\d+/abandon$")


def body_cap(path: str) -> int | None:
    """The cap for an unauthenticated path, None for every other path."""
    if _ABANDON.match(path):
        return ABANDON_CAP
    if _CALLBACK.match(path):
        return CALLBACK_CAP
    return None


class TooLarge(Exception):
    pass


async def _reject(send: Send) -> None:
    body = '{"detail":"حجم الطلب أكبر من المسموح"}'.encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class BodyCapMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        cap = body_cap(scope.get("path", "")) if scope["type"] == "http" else None
        if cap is None:
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers") or []).get(b"content-length")
        if length is not None and (not length.isdigit() or int(length) > cap):
            await _reject(send)
            return
        seen = 0
        started = False

        async def capped_receive() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > cap:
                    raise TooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, capped_receive, tracking_send)
        except TooLarge:
            if not started:
                await _reject(send)
