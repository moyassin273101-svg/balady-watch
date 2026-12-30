"""P2.2 robot runs (docs/API_CONTRACT_P2.md): the run button, launch/cancel/heartbeat/abandon,
the account queue, the case's runs, diagnostics, and the robot callbacks.

Thin layer over app.services.robots. Refusals carry an Arabic `detail`; a 409 about an
existing run also sets the `X-Run-Id` header.
"""
import json
import os
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy.orm import Session, sessionmaker

from app.services import robot_results
from app.services import robot_views as views
from app.services import robots as svc
from app.services.access import Principal
from app.services.audit import Actor
from app.services.robot_mock import run_mock

from .deps import get_db, require, require_global
from .errors import refusal
from .ratelimit import limit_anonymous, limit_robot_callback
from .request_context import bind_run_id
from .schemas_common import DbId
from .schemas_robots import (
    AbandonBody,
    AccountQueue,
    CallbackFileOut,
    CallbackResult,
    CallbackStepOut,
    PortalAccountOut,
    PortalAccountPeople,
    RobotDiagnostics,
    RobotRunDetail,
    RobotRunStarted,
)

router = APIRouter(tags=["robots"])
callbacks = APIRouter(prefix="/rpa", tags=["robot callbacks"],
                      dependencies=[Depends(limit_robot_callback), Depends(bind_run_id)])

NOT_FOUND = {404: {"description": "Not found or outside the caller's scope"}}


def _fail(e: svc.RobotError) -> HTTPException:
    error = refusal(e.status, e.message, e.code)       # a 409 a screen branches on: + code
    error.headers = {"X-Run-Id": str(e.run_id)} if e.run_id is not None else None
    return error


def web_origins() -> list[str]:
    return [o.strip() for o in os.getenv("WEB_ORIGINS", "http://localhost:3000").split(",")
            if o.strip()]


def _started(db: Session, run: Any, body: dict[str, Any] | None,
             tasks: BackgroundTasks) -> dict[str, Any]:
    if body is not None and run.provider == "mock":
        factory = sessionmaker(bind=db.get_bind())
        tasks.add_task(_mock, factory, run.tenant_id, run.id, body)
    start_before = (run.ready_at + svc.rpa_settings().start_timeout
                    if run.status == "ready" else None)
    return {"run_id": run.id, "status": run.status,
            "queue_position": views.queue_position(db, run), "start_before": start_before,
            "launch": body}


def _mock(factory: sessionmaker, tenant_id: str, run_id: int, body: dict[str, Any]) -> None:
    with factory() as session:
        run_mock(session, tenant_id, run_id, body)


@router.post("/tasks/{task_id}/robot-run", response_model=RobotRunStarted, status_code=201,
             responses={**NOT_FOUND, 403: {"description": "Not the account's robot operator"},
                        409: {"description": "Not an open robot step, or a run is active "
                                             "(X-Run-Id)"}})
def start_robot_run(task_id: DbId, tasks: BackgroundTasks,
                    principal: Principal = Depends(require("robots", "run")),
                    db: Session = Depends(get_db)) -> dict:
    """The "تشغيل الروبوت" button: a run `ready` (with the launch block) or `queued`."""
    try:
        run, body = svc.request_run(db, principal, task_id)
    except svc.RobotError as e:
        raise _fail(e) from e
    return _started(db, run, body, tasks)


@router.post("/robot-runs/{run_id}/launch", response_model=RobotRunStarted,
             responses={**NOT_FOUND, 409: {"description": "The run is not ready, or its process "
                                                          "is already live on the account "
                                                          "(`code`: run_already_live, X-Run-Id)"}})
def launch_robot_run(run_id: DbId, tasks: BackgroundTasks,
                     principal: Principal = Depends(require("robots", "run")),
                     db: Session = Depends(get_db)) -> dict:
    """Launch block of a `ready` run nobody launched yet. A launched run is never launched
    again: a second tab would start the same process beside the first."""
    try:
        run, body = svc.launch(db, principal, run_id)
    except svc.RobotError as e:
        raise _fail(e) from e
    return _started(db, run, body, tasks)


@router.post("/robot-runs/{run_id}/cancel", status_code=204,
             responses={**NOT_FOUND, 409: {"description": "Already finished"}})
def cancel_robot_run(run_id: DbId, principal: Principal = Depends(require("robots", "read")),
                     db: Session = Depends(get_db)) -> Response:
    """Cancel a queued, ready or running run (operator, licensing manager or admin); frees
    the account. A running run's later callbacks are refused; its console is told to stop."""
    try:
        svc.cancel(db, principal, run_id)
    except svc.RobotError as e:
        raise _fail(e) from e
    return Response(status_code=204)


@router.post("/robot-runs/{run_id}/heartbeat", status_code=204,
             responses={**NOT_FOUND, 409: {"description": "The run is not active; `code` says "
                                                          "why when it is over: run_cancelled "
                                                          "(stop the robot), run_completed, "
                                                          "run_failed, run_expired"}})
def robot_run_heartbeat(run_id: DbId, principal: Principal = Depends(require("robots", "run")),
                        db: Session = Depends(get_db)) -> Response:
    """The launching tab is open. Missing heartbeats fail the run with TAB_CLOSED. A 409
    on a run that is over carries `code`: only `run_cancelled` asks the tab to stop its robot."""
    try:
        svc.heartbeat(db, principal, run_id)
    except svc.RobotError as e:
        raise _fail(e) from e
    return Response(status_code=204)


async def _abandon_body(request: Request) -> AbandonBody:
    """The beacon's raw body (text/plain JSON). Only this is async: the route that uses the
    DB stays sync, so its blocking calls run in the thread pool, not on the event loop."""
    try:
        return AbandonBody.model_validate_json(await request.body())
    except ValueError as e:
        raise HTTPException(422, detail="الطلب ناقص") from e


@router.post("/robot-runs/{run_id}/abandon", status_code=204,
             openapi_extra={"requestBody": {"required": True, "content": {
                 "text/plain": {"schema": AbandonBody.model_json_schema()},
                 "application/json": {"schema": AbandonBody.model_json_schema()}}}},
             responses={403: {"description": "Wrong launch token"}},
             dependencies=[Depends(limit_anonymous), Depends(bind_run_id)])
def abandon_robot_run(run_id: DbId, body: AbandonBody = Depends(_abandon_body),
                      db: Session = Depends(get_db)) -> Response:
    """navigator.sendBeacon on pagehide: fails the run with TAB_CLOSED. No Authorization
    header (a beacon cannot send one): the body's launch token proves the tab. Send it as
    text/plain JSON so the beacon needs no CORS preflight. Idempotent."""
    try:
        svc.abandon(db, run_id, body.token)
    except svc.RobotError as e:
        raise _fail(e) from e
    return Response(status_code=204)


@router.get("/portal-accounts/{key}/queue", response_model=AccountQueue,
            responses=NOT_FOUND)
def get_account_queue(key: str, principal: Principal = Depends(require("robots", "read")),
                      db: Session = Depends(get_db)) -> dict:
    """The account's current run and the waiting ones, in order. Runs outside the caller's
    scope show without case, task, branch or requester."""
    try:
        return views.account_queue(db, principal, key)
    except svc.RobotError as e:
        raise _fail(e) from e


@router.get("/cases/{case_id}/robot-runs", response_model=list[RobotRunDetail],
            responses=NOT_FOUND)
def get_case_robot_runs(case_id: DbId, principal: Principal = Depends(require("cases", "read")),
                        db: Session = Depends(get_db)) -> list[dict]:
    """The case's robot runs, newest first, with steps and screenshot URLs (15 minutes)."""
    runs = views.list_case_runs(db, principal, case_id)
    if runs is None:
        raise HTTPException(404, detail="هذه الحالة غير موجودة")
    return runs


@router.get("/robots/diagnostics", response_model=RobotDiagnostics)
def get_robot_diagnostics(principal: Principal = Depends(require("robots", "diagnose")),
                          db: Session = Depends(get_db)) -> dict:
    """Server side of the robot diagnostics page (accounts, lock, queue, robots, config,
    recent failures). The page adds Robot JS checks from the operator's browser."""
    return views.diagnostics(db, principal, web_origins())


@router.put("/admin/portal-accounts/{key}", response_model=PortalAccountOut,
            tags=["admin"], responses={404: {"description": "Unknown account"},
                                       422: {"description": "Unknown user, or the operator "
                                                            "lacks the robot_operator role"}})
def set_portal_account_people(key: str, body: PortalAccountPeople,
                              principal: Principal = Depends(require_global("users", "manage")),
                              db: Session = Depends(get_db)) -> dict:
    """Admin: the account's Nafath owner and its one robot operator (audited)."""
    actor = Actor(label=principal.email, user_id=principal.user_id)
    try:
        a = svc.set_account_people(db, principal.tenant_id, key, actor,
                                   nafath_owner_user_id=body.nafath_owner_user_id,
                                   robot_operator_user_id=body.robot_operator_user_id)
    except svc.RobotError as e:
        raise _fail(e) from e
    return {"key": a.key, "display_name_ar": a.display_name_ar,
            "nafath_owner_user_id": a.nafath_owner_user_id,
            "robot_operator_user_id": a.robot_operator_user_id}


# --- Robot callbacks (Bearer = the run's callback token, not Keycloak) ---------------------

Authorization = Annotated[str | None, Header(description="Bearer <run callback token>")]


def _token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


@callbacks.post("/runs/{run_id}/steps", response_model=CallbackStepOut,
                responses={401: {"description": "Bad token"},
                           409: {"description": "Run finished"}})
def robot_step(run_id: DbId,
                     meta: Annotated[str, Form(max_length=8000, description="JSON step")],
                     screenshot: Annotated[UploadFile | None, File()] = None,
                     authorization: Authorization = None,
                     db: Session = Depends(get_db)) -> dict:
    """Robot contract §5.1: a milestone (+ optional PNG/JPEG ≤ 5 MB)."""
    try:
        run = svc.callback_run(db, run_id, _token(authorization))
        try:
            data = json.loads(meta)
        except ValueError as e:
            raise svc.RobotError("بيانات الخطوة ناقصة أو غير صحيحة", 422) from e
        shot = None
        if screenshot is not None:
            shot = (screenshot.file.read(svc.MAX_SCREENSHOT + 1),
                    screenshot.content_type or "")
        step = svc.record_step(db, run, data if isinstance(data, dict) else {}, shot)
    except svc.RobotError as e:
        raise _fail(e) from e
    return {"seq": step.seq, "status": step.status}


@callbacks.post("/runs/{run_id}/files", response_model=CallbackFileOut,
                responses={401: {"description": "Bad token"},
                           409: {"description": "Run finished"}})
def robot_file(run_id: DbId, kind: Annotated[str, Form()],
                     file: Annotated[UploadFile, File(description="PDF ≤ 10 MB")],
                     authorization: Authorization = None,
                     db: Session = Depends(get_db)) -> dict:
    """Robot contract §5.2: a file (license PDF) becomes a document of the run's case."""
    try:
        run = svc.callback_run(db, run_id, _token(authorization))
        data = file.file.read(svc.MAX_FILE + 1)
        doc = svc.record_file(db, run, kind, file.filename or "file.pdf",
                              file.content_type or "", data)
    except svc.RobotError as e:
        raise _fail(e) from e
    return {"file_id": doc.id}


@callbacks.post("/runs/{run_id}/result", status_code=204,
                responses={401: {"description": "Bad token"},
                           409: {"description": "A different result was already recorded"}})
def robot_result(run_id: DbId, body: CallbackResult, authorization: Authorization = None,
                 db: Session = Depends(get_db)) -> Response:
    """Robot contract §5.3: the end of the run. Idempotent."""
    try:
        run = svc.callback_run(db, run_id, _token(authorization), allow_finished=True)
        robot_results.record_result(db, run, body.model_dump())
    except svc.RobotError as e:
        raise _fail(e) from e
    return Response(status_code=204)
