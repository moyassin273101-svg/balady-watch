"""Refused attempts in the audit log (rule 10, docs/AUDIT.md).

A 403 answered to a signed-in user writes one `access.denied` row under their name: the
route, its path values, the Arabic reason and the request id. It covers both refusals: the
role does not allow the operation at all (require(), require_global()) and the object is
not the caller's to change (a task assigned to someone else, a run of another operator).

Not written: a 401 (no user to name; the access log and the failed sign-in limit have it),
a 404 for an object outside the caller's scope (it is answered like a missing one), and a
refused robot token (no user). A user's refusals are bounded by their rate limit
(api/ratelimit.py), so the append-only table cannot be flooded through this.

The row is written in its own session after the request's transaction is over; when that
write fails the 403 is still answered and the failure is logged.
"""
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import Response

from app import log_context
from app.services import audit

from .deps import get_db
from .request_context import route_template

log = logging.getLogger("balady_watch.audit")

# The row's entity when the route names one in its path (first match wins).
PARAM_ENTITIES: dict[str, str] = {"task_id": "task", "run_id": "robot_run", "case_id": "case",
                                  "user_id": "user"}
MAX_DETAIL = 500


def audit_target(request: Request, entity: str, entity_id: object) -> None:
    """For a route whose object comes in the body (POST /documents: the case): what a
    refusal of this request is recorded against."""
    request.state.audit_target = (entity, entity_id)


def _target(request: Request) -> tuple[str, object | None]:
    explicit = getattr(request.state, "audit_target", None)
    if explicit is not None:
        return explicit
    for name, entity in PARAM_ENTITIES.items():
        if name in request.path_params:
            return entity, request.path_params[name]
    return "route", None


def _write(request: Request, tenant_id: str, user_id: int, detail: object) -> None:
    entity, entity_id = _target(request)
    after: dict[str, Any] = {
        "method": request.method, "route": route_template(request.scope),
        "params": {k: str(v) for k, v in request.path_params.items()},
        "detail": str(detail)[:MAX_DETAIL]}
    provider = request.app.dependency_overrides.get(get_db, get_db)
    for db in provider():               # the generator closes the session when it is done
        audit.record_denied(db, tenant_id, user_id, entity, entity_id, after)


async def _on_http_error(request: Request, error: HTTPException) -> Response:
    fields = log_context.current()
    tenant_id, user_id = fields.get("tenant_id"), fields.get("user_id")
    if error.status_code == 403 and tenant_id and isinstance(user_id, int):
        try:
            await run_in_threadpool(_write, request, tenant_id, user_id, error.detail)
        except Exception:       # the refusal stands; the missing row is an operator's alarm
            log.exception("audit row of a refused request was not written")
    return await http_exception_handler(request, error)


def install(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _on_http_error)  # type: ignore[arg-type]
