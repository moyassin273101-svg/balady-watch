"""API versioning (docs/API_CONTRACT_P2.md "Versioning").

Every router is mounted twice with the same handlers and the same dependencies:
- under /api/v1, the published contract (openapi.json lists these paths only);
- at its old unversioned path, hidden from the schema, for one release so the web app and the
  robots keep working while they move. These aliases answer with `Deprecation: true` and a
  `Link` to their /api/v1 successor, except the robot callbacks (/rpa/...), which stay
  unchanged: a robot reaches /api/v1/rpa/... by setting its callback_base_url to
  <API>/api/v1 (docs/rpa/BALADY_ROBOT_CONTRACT.md), without a payload change.
"""
import re
from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from typing import Any

from fastapi import APIRouter, FastAPI, routing
from fastapi.routing import APIRoute
from starlette.routing import compile_path

API_V1 = "/api/v1"
UNCHANGED_PREFIXES = ("/rpa/",)        # robot callbacks: old path kept as is, not deprecated

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def stable_operation_id(route: APIRoute) -> str:
    """FastAPI's default operation id (fastapi.utils.generate_unique_id) computed on the path
    without /api/v1, so operation ids and generated body schema names stay what web/'s types
    already use: the version shows in the paths only."""
    operation_id = re.sub(r"\W", "_", f"{route.name}{unversioned(route.path_format)}")
    return f"{operation_id}_{sorted(route.methods)[0].lower()}"


def mount(app: FastAPI, routers: Sequence[APIRouter]) -> None:
    """Each router under /api/v1 (published) and at its old path (hidden alias)."""
    for router in routers:
        app.include_router(router, prefix=API_V1, generate_unique_id_function=stable_operation_id)
    for router in routers:
        app.include_router(router, include_in_schema=False)


def unversioned(path: str) -> str:
    """The path without the /api/v1 prefix (the alias path); other paths unchanged."""
    return path[len(API_V1):] if path.startswith(API_V1 + "/") else path


def alias_patterns(app: FastAPI) -> list[re.Pattern[str]]:
    """The path regexes of the deprecated aliases: every API route outside /api/v1, except
    the robot callbacks. FastAPI keeps included routers lazily, so the paths come from the
    same walk its OpenAPI generator uses (as in api/errors.py)."""
    paths = {ctx.path_format for ctx in routing.iter_route_contexts(app.routes)
             if isinstance(ctx.original_route, APIRoute)}
    return [compile_path(p)[0] for p in sorted(paths)
            if not p.startswith(API_V1 + "/") and not p.startswith(UNCHANGED_PREFIXES)]


class DeprecatedAliasMiddleware:
    """Adds `Deprecation: true` and `Link: </api/v1...>; rel="successor-version"` to every
    response of a deprecated alias (RFC 9745). The patterns are read from the app's routes on
    the first request, after every router is mounted."""

    def __init__(self, app: ASGIApp, routes_of: Callable[[], list[re.Pattern[str]]]) -> None:
        self.app = app
        self._routes_of = routes_of
        self._patterns: list[re.Pattern[str]] | None = None

    def _is_alias(self, path: str) -> bool:
        if self._patterns is None:
            self._patterns = self._routes_of()
        return any(p.match(path) for p in self._patterns)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not self._is_alias(path):
            await self.app(scope, receive, send)
            return
        link = f'<{API_V1}{path}>; rel="successor-version"'.encode()

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []),
                                      (b"deprecation", b"true"), (b"link", link)]
            await send(message)

        await self.app(scope, receive, send_with_headers)
