"""The case event outbox (`case_events`, DESIGN §7 "اللايف"): what the SSE stream sends.

Writers call emit() in the same transaction as the change. A payload only names what changed
(ids); app.services.stream renders it for the reader when the event is sent. Nothing here
imports another service, so every service can emit.
"""
from typing import Any

from sqlalchemy.orm import Session

from app import log_context
from app.models import EVENT_TYPES, CaseEvent


def emit(session: Session, tenant_id: str, case_id: int, type_: str,
         payload: dict[str, Any] | None = None) -> CaseEvent:
    """Queue an event for the case's live stream. Adds to the session; the caller commits
    it together with the change it describes."""
    if type_ not in EVENT_TYPES:
        raise ValueError(f"unknown case event type: {type_}")
    event = CaseEvent(tenant_id=tenant_id, case_id=case_id, type=type_,
                      payload_json=payload or {}, request_id=log_context.request_id())
    session.add(event)
    return event
