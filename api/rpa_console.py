"""The robot PC's console (docs/rpa/OPERATOR_CONSOLE.md, MVP): config, the stream of ready
runs, reserving one and the heartbeat. Thin layer over app.services.robot_console; the
process then reports through the existing /rpa/runs/{id} callbacks."""
import asyncio
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session, sessionmaker

from app.services import robot_console as svc
from app.services.access import Principal
from app.services.robot_errors import RobotError
from app.timeutil import utc_now

from .deps import get_db, require_global, token_expiry
from .schemas_common import DbId
from .schemas_rpa_console import (
    ConsoleConfig,
    ConsoleHeartbeat,
    ConsoleReservation,
    ConsoleRunReady,
    ConsoleState,
)
from .stream import PING, EventStreamResponse, _seconds

router = APIRouter(prefix="/rpa/console", tags=["robot console"])
listen = require_global("rpa_console", "listen")
report = require_global("rpa_console", "report")
NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"description": "Not found in the caller's tenant"}}


def _fail(e: RobotError) -> HTTPException:
    headers = {"X-Run-Id": str(e.run_id)} if e.run_id is not None else None
    return HTTPException(e.status, detail=e.message, headers=headers)


@router.get("/config", response_model=ConsoleConfig)
def get_config(principal: Principal = Depends(listen)) -> dict[str, Any]:
    """The processes this device may start and its timings, from server configuration."""
    s = svc.settings()
    return {"processes": list(s.processes), "heartbeat_seconds": s.heartbeat_seconds,
            "start_seconds": s.start_seconds}


def _ready(factory: sessionmaker, tid: str) -> list[dict[str, Any]]:
    with factory() as session:      # a short session per read, never held by the stream
        return svc.ready_runs(session, tid)


@router.get("/stream", response_class=EventStreamResponse,
            responses={200: {"description": "Server-Sent Events (text): `event: run_ready` "
                                            "whose `data` is the JSON of ConsoleRunReady "
                                            "{run_id, action}, for each ready, unreserved run "
                                            "of an allowed process; a `: ping` comment "
                                            "keeps it open."}})
async def stream(request: Request, principal: Principal = Depends(listen),
                 expires_at: datetime | None = Depends(token_expiry),
                 db: Session = Depends(get_db)) -> EventStreamResponse:
    """Ready runs of the caller's tenant. Closes at the token's expiry (or SSE_MAX_SECONDS):
    reconnect with a fresh token; runs still ready are sent again."""
    factory = sessionmaker(bind=db.get_bind())
    db.close()                      # release the request's connection for the stream's life
    lifetime = _seconds("SSE_MAX_SECONDS", 900)
    if expires_at is not None:
        lifetime = min(lifetime, (expires_at - utc_now()).total_seconds())
    deadline = time.monotonic() + lifetime
    return EventStreamResponse(
        _events(request, factory, principal.tenant_id, deadline),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _events(request: Request, factory: sessionmaker, tid: str, deadline: float,
                  clock: Callable[[], float] = time.monotonic) -> AsyncIterator[str]:
    """The stream's body. Nothing is sent at or after `deadline` (the token's expiry): it is
    checked after each read and before each event, since a read or a send can outlast it."""
    poll, ping = _seconds("SSE_POLL_SECONDS", 1), _seconds("SSE_PING_SECONDS", 15)
    sent: set[tuple[int, int]] = set()      # (run, generation): a released run returns
    last = clock()
    while clock() < deadline:
        ready = await run_in_threadpool(_ready, factory, tid)
        sent &= {(r["run_id"], r["generation"]) for r in ready}
        for item in ready:
            key = (item["run_id"], item["generation"])
            if clock() >= deadline:
                return
            if key not in sent:
                sent.add(key)
                last = clock()
                data = ConsoleRunReady(run_id=item["run_id"], action=item["action"])
                yield f"event: run_ready\ndata: {data.model_dump_json()}\n\n"
        if clock() >= deadline:
            return
        if clock() - last >= ping:
            yield PING
            last = clock()
        if await request.is_disconnected():
            return
        await asyncio.sleep(poll)


@router.post("/runs/{run_id}/reserve", response_model=ConsoleReservation,
             responses={**NOT_FOUND, 403: {"description": "Process not allowed for consoles"},
                        409: {"description": "Already reserved or not ready"}})
def reserve(run_id: DbId, principal: Principal = Depends(report),
            db: Session = Depends(get_db)) -> dict[str, Any]:
    """Reserve a ready run (one device, once) and get its launch block: the run's own
    callback token, shown once. Not started in time, the reservation is released."""
    try:
        run, body = svc.reserve(db, principal, run_id)
    except RobotError as e:
        raise _fail(e) from None
    return {"run_id": run.id, "action": run.action, "reserved_at": run.reserved_at,
            "launch": body}


@router.post("/heartbeat", response_model=ConsoleState, responses=NOT_FOUND)
def heartbeat(body: ConsoleHeartbeat, principal: Principal = Depends(report),
              db: Session = Depends(get_db)) -> ConsoleState:
    """The device is alive; `run_id` while it executes a reserved run. `stop_run` tells it
    to stop that run's process (the run was cancelled, failed or expired)."""
    try:
        beat = svc.heartbeat(db, principal, body.run_id)
    except RobotError as e:
        raise _fail(e) from None
    return ConsoleState(state=beat.console.state, last_seen_at=beat.console.last_seen_at,
                        stop_run=beat.stop_run, ended_reason=beat.ended_reason)
