"""The case's live event stream (Server-Sent Events, docs/API_CONTRACT_P2.md).

Thin layer over app.services.stream: this module only does the HTTP side (headers, the SSE
wire format, polling the outbox, pings). The stream never outlives the caller's access
token: it closes at the token's expiry (or SSE_MAX_SECONDS) and the client reconnects with a
fresh token and Last-Event-ID.
"""
import asyncio
import os
import time
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.services.access import Principal
from app.services.stream import Batch, StreamEvent, read_events

from .cases import CASE_NOT_FOUND
from .deps import get_db, require, token_expiry
from .schemas import RobotRunItem, TaskOut
from .schemas_live import AgentStepOut, CaseStateEvent, RobotStepEvent

router = APIRouter(tags=["cases"])

# Each event's data has the shape of the matching REST item.
EVENT_MODELS: dict[str, type[BaseModel]] = {
    "agent_step": AgentStepOut, "robot_step": RobotStepEvent, "robot_run": RobotRunItem,
    "task": TaskOut, "case": CaseStateEvent,
}
PING = ": ping\n\n"


def _seconds(name: str, default: str) -> float:
    return float(os.getenv(name, default))


def sse(event: StreamEvent) -> str:
    """One event on the wire. The JSON is a single line, as SSE `data:` needs."""
    data = EVENT_MODELS[event.type].model_validate(event.data).model_dump_json()
    return f"id: {event.id}\nevent: {event.type}\ndata: {data}\n\n"


def _read(factory: sessionmaker, principal: Principal, case_id: int,
          after_id: int) -> Batch | None:
    # A short session per read: a stream open for minutes must not hold a DB connection.
    with factory() as session:
        return read_events(session, principal, case_id, after_id)


@router.get("/cases/{case_id}/events/stream", response_class=StreamingResponse,
            responses={200: {"description": "Server-Sent Events. Each event: `id` (resume "
                                            "with Last-Event-ID), `event` (agent_step | "
                                            "robot_step | robot_run | task | case) and "
                                            "`data` (JSON in the matching REST shape).",
                             "content": {"text/event-stream": {"schema": {"type": "string"}}}},
                       404: {"description": "Not found or outside the caller's scope"}})
async def stream_case_events(
        case_id: int, request: Request,
        last_event_id: Annotated[int | None, Header(
            alias="Last-Event-ID", ge=0,
            description="Send only the events after this id. Without it the case's whole "
                        "history is sent first.")] = None,
        principal: Principal = Depends(require("cases", "read")),
        expires_at: datetime | None = Depends(token_expiry),
        db: Session = Depends(get_db)) -> StreamingResponse:
    """Live events of a case: agent steps, robot runs and steps, task and case changes.

    Authentication is the bearer token in the `Authorization` header (never in the URL), so
    the browser needs a fetch-based SSE client. A `: ping` comment keeps proxies open. The
    server closes the stream when the case is closed or cancelled, and when the access token
    expires: reconnect with a fresh token and `Last-Event-ID`."""
    factory = sessionmaker(bind=db.get_bind())
    # The request's session has done its work (the caller is loaded). Release it now: left
    # open it would keep a transaction and a connection for the stream's whole life.
    db.close()
    first = await run_in_threadpool(_read, factory, principal, case_id, last_event_id or 0)
    if first is None:
        raise HTTPException(404, detail=CASE_NOT_FOUND)
    poll, ping = _seconds("SSE_POLL_SECONDS", "1"), _seconds("SSE_PING_SECONDS", "15")
    lifetime = _seconds("SSE_MAX_SECONDS", "900")
    if expires_at is not None:
        lifetime = min(lifetime, (expires_at - datetime.utcnow()).total_seconds())
    deadline = time.monotonic() + lifetime

    async def events() -> AsyncIterator[str]:
        batch: Batch | None = first
        last_sent = time.monotonic()
        while batch is not None:               # None: the case left the caller's scope
            for event in batch.events:
                yield sse(event)
                last_sent = time.monotonic()
            if batch.finished or time.monotonic() >= deadline:
                return
            if not batch.events:
                if time.monotonic() - last_sent >= ping:
                    yield PING
                    last_sent = time.monotonic()
                await asyncio.sleep(poll)
            if await request.is_disconnected():
                return
            batch = await run_in_threadpool(_read, factory, principal, case_id, batch.last_id)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
