"""Error responses in the API contract (openapi.json): every status an endpoint can return.

Security weekly #1 (schemathesis ST103) found 401/403 on every protected endpoint, and
400/404/409/413/415/502 on some, missing from openapi.json; web/ types its error handling
from it. Every error body is `{"detail": "<Arabic message>"}` (ErrorOut), except FastAPI's
own request validation, `{"detail": [{loc, msg, type}, ...]}`, so a 422 is documented as
either shape.

document_errors(app) runs once, before the schema is generated:
  - a route that depends on get_principal (require(), require_global()): 401 (no or bad
    token), 403 (role, scope, suspended account), 503 (Keycloak unreachable);
  - a route with a body: 400 (the body could not be parsed);
  - a route with parameters or a body: 422 in both shapes;
  - ROUTE_ERRORS: what the endpoint itself or its service raises.
A status the route already documents keeps its own description.
"""
import json
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from fastapi import HTTPException, Request, routing
from fastapi.dependencies.models import Dependant
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from starlette.routing import BaseRoute

from api.deps import get_principal

# Refusals a screen branches on carry a stable `code` next to the Arabic sentence (the
# sentence may be reworded; the code is part of the contract and is only ever added to).
ERROR_CODES: tuple[str, ...] = (
    "case_decision_required",     # 409: say what happens to the running renewal case
    "case_robot_busy",            # 409: a robot is working on the old license's case
    "several_running_cases",      # 409: more than one running case on the old licenses
    "other_case_running",         # 409: a suspension-lift or reissue case is running
    "license_unchanged",          # 409: same number and expiry as the current license
    "draft_expired",              # 410
    "import_already_committed",   # 409: reading the preview of a committed import
    "import_expired",             # 410
    "import_changed",             # 409: data or permissions changed since the preview
    "asset_archived",             # 409: the license has a newer version
    "branch_code_taken",          # 409: the branch code is used (also by an inactive one)
    "branch_has_running_cases",   # 409: deactivating a branch with a running case
    "branch_inactive",            # 409: adding a license to a deactivated branch
    "proof_missing",              # 409: a staged step (v5) is never done without its proof
    "run_cancelled",              # 409, tab heartbeat: the run was cancelled: stop the robot
    "run_completed",              # 409, tab heartbeat: the robot finished: nothing to stop
    "run_failed",                 # 409, tab heartbeat: the run failed (error or timeout)
    "run_expired",                # 409, tab heartbeat: the run was not started in time
    "run_already_live",           # 409, launch: the process is already live on the account
    "violation_case_running",     # 409: a case of this type runs for the violation
)


CODED_STATUSES: tuple[int, ...] = (409, 410)


class CodedError(HTTPException):
    """A refusal with a machine-readable code: {"detail": "<Arabic>", "code": "<code>"}."""

    def __init__(self, status_code: int, detail: str, code: str) -> None:
        super().__init__(status_code, detail=detail)
        self.code = code


def refusal(status: int, detail: str, code: str | None = None) -> HTTPException:
    """The HTTP error of a service refusal, with its code when it has a known one. Only a
    409 or 410 carries a code: a 403 must stay a plain HTTPException so that its denial is
    audited (api/audit_denied.py), and a 429 keeps its Retry-After header."""
    if code in ERROR_CODES and status in CODED_STATUSES:
        return CodedError(status, detail, code)
    return HTTPException(status, detail=detail)


async def coded_error_handler(_request: Request, error: CodedError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, headers=error.headers,
                        content={"detail": error.detail, "code": error.code})


class ErrorOut(BaseModel):
    """Every error the platform raises: one Arabic message for the user."""
    detail: str
    code: str | None = Field(None, description="Only on refusals a screen branches on "
                             "(409/410): a stable machine-readable code, one of "
                             + ", ".join(ERROR_CODES))
    request_id: str | None = Field(None, description="Only on a 500: quote it to support "
                                   "(the trace is in the server log, never in the response)")


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ValidationErrors(BaseModel):
    """FastAPI's request validation error (a parameter or body field is invalid)."""
    detail: list[ValidationIssue]


DESCRIPTIONS = {
    400: "The request body could not be parsed (or the uploaded file is empty)",
    401: "Missing, invalid or expired token",
    403: "Not allowed: role, scope or a suspended account",
    404: "Not found, or outside the caller's scope",
    409: "Conflicts with the current state",
    410: "The link has expired or was already used",
    413: "The request body or file is too large",
    415: "Unsupported file type",
    422: "Invalid input: FastAPI's field errors (a list) or the platform's message (a string)",
    429: "Too many requests (the caller's rate limit, or the LLM provider's); retry after "
         "the Retry-After header's seconds",
    500: "The stored workflow template differs from the code",
    502: "The LLM provider failed to read the certificate",
    503: "A dependency is unavailable (Keycloak, or file storage misconfigured)",
}
LOGIN = (401, 403, 503)
RETRY_AFTER = {"Retry-After": {"description": "Seconds to wait before retrying (rate limit)",
                               "schema": {"type": "integer", "minimum": 1}}}
CALLBACK = (401, 409, 413, 422, 503)        # robot callbacks: run token, not Keycloak

# endpoint function name -> statuses it (or its service) raises, besides LOGIN/400/422.
ROUTE_ERRORS: dict[str, tuple[int, ...]] = {
    "create_user": (409,),
    "grant_role": (404, 409),
    "revoke_role": (404, 409),
    "create_robot_definition": (409,),
    "update_robot_definition": (404, 409),
    "update_case_trigger": (404,),
    "get_case_detail": (404,),
    "get_case_agent_steps": (404,),
    "get_case_robot_runs": (404,),
    "stream_case_events": (404,),
    "upload_license": (404, 409, 413, 415, 429, 502),
    "check": (500,),
    "start_robot_run": (404, 409),
    "launch_robot_run": (404, 409),
    "cancel_robot_run": (404, 409),
    "robot_run_heartbeat": (404, 409),
    "abandon_robot_run": (403, 413),
    "get_account_queue": (404,),
    "set_portal_account_people": (404,),
    "reserve": (403, 404, 409),
    "heartbeat": (404,),
    "robot_step": CALLBACK,
    "robot_file": CALLBACK,
    "robot_result": CALLBACK,
    "complete_task": (404, 409),
    "record_portal_submission": (403, 404, 409),
    "recheck_proof": (403, 404, 409),
    "record_masar_reply": (403, 404, 409),
    "take_closure_decision": (403, 404, 409),
    "decide_task": (404, 409),
    "resolve_task_link": (404, 410),
    "upload_document": (404, 409, 413, 415),
    "extract_license": (404, 409, 413, 415, 502, 503),
    "get_license_draft": (404, 410),
    "confirm_license_draft": (404, 409, 410),
    "set_asset_status": (404, 409),
    "preview_asset_status": (404, 409),
    "get_asset": (404,),
    "create_branch": (403, 409),
    "get_branch": (404,),
    "list_branch_details": (),
    "update_branch": (403, 404, 409),
    "preview_master_import": (413, 415),
    "get_master_import": (404, 409, 410),
    "commit_master_import": (404, 409, 410),
    "get_asset_documents": (404,),
    "open_violation_case": (404, 409),
    "preview_license_import": (413, 415),
    "get_license_import": (404, 409, 410),
    "commit_license_import": (404, 409, 410),
}


def _calls(dependant: Dependant, target: Any) -> bool:
    return any(d.call is target or _calls(d, target) for d in dependant.dependencies)


def route_statuses(route: APIRoute) -> list[int]:
    """The error statuses `route` documents (sorted)."""
    statuses: set[int] = set(ROUTE_ERRORS.get(route.name, ()))
    statuses.add(429)                       # every route is rate limited (api/ratelimit.py)
    if _calls(route.dependant, get_principal):
        statuses.update(LOGIN)
    if route.body_field is not None:
        statuses.update((400, 422))
    params = route.dependant
    if params.path_params or params.query_params or params.header_params:
        statuses.add(422)
    return sorted(statuses)


def _ref(name: str) -> dict[str, str]:
    return {"$ref": f"#/components/schemas/{name}"}


def api_routes(routes: Sequence[BaseRoute]) -> Iterator[tuple[str, APIRoute]]:
    """(path with the router prefix, route) of every route in the schema. FastAPI 0.16x keeps
    included routers lazily (app.routes holds `_IncludedRouter`s); iter_route_contexts is
    what its own OpenAPI generator walks."""
    contexts = getattr(routing, "iter_route_contexts", None)
    if contexts is None:                                   # older FastAPI: routes are flat
        pairs: Iterable[tuple[Any, Any]] = ((r, r) for r in routes)
    else:
        pairs = ((c.original_route, c) for c in contexts(routes))
    for route, effective in pairs:
        if isinstance(route, APIRoute) and getattr(effective, "include_in_schema", False):
            yield effective.path_format, route


def document_errors(schema: dict, routes: Sequence[BaseRoute]) -> dict:
    """Add every route's error responses to the generated `schema` (in place; returned)."""
    components = schema.setdefault("components", {}).setdefault("schemas", {})
    for model in (ErrorOut, ValidationErrors):
        defs = model.model_json_schema(ref_template="#/components/schemas/{model}")
        components.update(defs.pop("$defs", {}))
        components[model.__name__] = defs
    either = {"anyOf": [_ref("ValidationErrors"), _ref("ErrorOut")]}
    for path, route in api_routes(routes):
        for method in route.methods:
            operation = schema["paths"][path][method.lower()]
            responses = operation.setdefault("responses", {})
            for status in route_statuses(route):
                own = responses.get(str(status), {}).get("description")
                responses[str(status)] = {
                    "description": own if own and status != 422 else DESCRIPTIONS[status],
                    "content": {"application/json": {
                        "schema": either if status == 422 else _ref("ErrorOut")}}}
                if status == 429:
                    responses["429"]["headers"] = RETRY_AFTER
    for name in ("HTTPValidationError", "ValidationError"):      # FastAPI's, now replaced
        if f'"#/components/schemas/{name}"' not in json.dumps(schema):
            components.pop(name, None)
    return schema
