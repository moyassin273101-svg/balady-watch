"""The case's live event stream (Server-Sent Events, docs/API_CONTRACT_P2.md).

Thin layer over app.services.stream: this module only does the HTTP side (headers, the SSE
wire format, polling the outbox, pings). The stream never outlives the caller's access
token: it closes at the token's expiry (or SSE_MAX_SECONDS) and the client reconnects with a
fresh token and Last-Event-ID.
"""
import asyncio
import logging
import os
import time
from collections import deque
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.services.access import Principal
from app.services.stream import LOOK_BACK_IDS, Batch, StreamEvent, read_events
from app.timeutil import utc_now

from .cases import CASE_NOT_FOUND
from .deps import get_db, require, token_expiry
from .schemas import TaskOut
from .schemas_common import INT32_MAX, DbId
from .schemas_live import AgentStepOut, CaseStateEvent, CaseStreamEvent, RobotStepEvent
from .schemas_robots import RobotRunItem
from .versioning import API_V1

log = logging.getLogger("balady_watch.api.stream")
router = APIRouter(tags=["cases"])

# Each event's data has the shape of the matching REST item.
EVENT_MODELS: dict[str, type[BaseModel]] = {
    "agent_step": AgentStepOut, "robot_step": RobotStepEvent, "robot_run": RobotRunItem,
    "task": TaskOut, "case": CaseStateEvent,
}
PING = ": ping\n\n"


class EventStreamResponse(StreamingResponse):
    media_type = "text/event-stream"


def event_stream_schema(spec: dict) -> dict:
    """Each message as it is on the wire: SSE fields are text, so `id` is a string of digits
    and `data` a string holding the event's JSON (`contentMediaType` + `contentSchema`, the
    OpenAPI 3.2 way to describe an event stream). Validators that read the stream (schemathesis
    ST108) then check what is really sent. The typed `*StreamEvent` components stay for code
    generators."""
    ok = spec["paths"][f"{API_V1}/cases/{{case_id}}/events/stream"]["get"]["responses"]["200"]
    ok["content"]["text/event-stream"]["schema"] = {"oneOf": [
        {"title": f"{event} event", "type": "object", "required": ["id", "event", "data"],
         "properties": {
             "id": {"type": "string", "pattern": "^[0-9]+$"},
             "event": {"type": "string", "const": event},
             "data": {"type": "string", "contentMediaType": "application/json",
                      "contentSchema": {"$ref": f"#/components/schemas/{model.__name__}"}}}}
        for event, model in EVENT_MODELS.items()]}
    return spec


def _seconds(name: str, default: float) -> float:
    """A duration setting from the environment; a bad value falls back to the default."""
    raw = os.getenv(name)
    try:
        value = default if raw is None else float(raw)
    except ValueError:
        value = -1
    if value < 0:
        log.warning("%s=%r is not a number of seconds >= 0; using %s", name, raw, default)
        return default
    return value


def sse(event: StreamEvent) -> str:
    """One event on the wire. The JSON is a single line, as SSE `data:` needs."""
    data = EVENT_MODELS[event.type].model_validate(event.data).model_dump_json()
    return f"id: {event.id}\nevent: {event.type}\ndata: {data}\n\n"


def _read(factory: sessionmaker, principal: Principal, case_id: int, after_id: int,
          sent: tuple[int, ...] = ()) -> Batch | None:
    # A short session per read: a stream open for minutes must not hold a DB connection.
    look_back = timedelta(seconds=_seconds("SSE_LOOK_BACK_SECONDS", 10))
    with factory() as session:
        return read_events(session, principal, case_id, after_id, sent=sent,
                           look_back=look_back)


@router.get("/cases/{case_id}/events/stream", response_class=EventStreamResponse,
            responses={200: {"description": "Server-Sent Events. Each message has `id` "
                                            "(resume with Last-Event-ID), `event` and `data` "
                                            "(JSON); the schema describes the three together, "
                                            "one variant per event type.",
                             "model": CaseStreamEvent},
                       404: {"description": "Not found or outside the caller's scope"}})
async def stream_case_events(
        case_id: DbId, request: Request,
        last_event_id: Annotated[int | None, Header(
            alias="Last-Event-ID", ge=0, le=INT32_MAX,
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
    poll, ping = _seconds("SSE_POLL_SECONDS", 1), _seconds("SSE_PING_SECONDS", 15)
    lifetime = _seconds("SSE_MAX_SECONDS", 900)
    if expires_at is not None:
        lifetime = min(lifetime, (expires_at - utc_now()).total_seconds())
    deadline = time.monotonic() + lifetime

    async def events() -> AsyncIterator[str]:
        batch: Batch | None = first
        last_sent = time.monotonic()
        sent: deque[int] = deque(maxlen=LOOK_BACK_IDS)    # not to send a late commit twice
        while batch is not None:               # None: the case left the caller's scope
            for event in batch.events:
                yield sse(event)
                sent.append(event.id)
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
            batch = await run_in_threadpool(_read, factory, principal, case_id,
                                            batch.last_id, tuple(sent))

    return EventStreamResponse(
        events(), headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
