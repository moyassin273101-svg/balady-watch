"""Agent decisions and the live event outbox (DESIGN §2, §9; P2.3).

`agent_steps`: one row per decision of the Renewal Agent, with a short Arabic summary that
is ready to display (never the model's raw reasoning; prompts and traces stay in Langfuse).
`case_events`: an append-only outbox read by the SSE stream (GET /cases/{id}/events/stream).
An event's payload only points at what changed (ids); the stream renders the row as it is
when read, for the reader, so no stale or scope-sensitive data is stored here.
"""
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.tenancy import TenantScoped

AGENT_DECISIONS = ("approved", "rejected", "retry", "info", "handoff_human")
EVENT_TYPES = ("agent_step", "robot_step", "robot_run", "task", "case")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class AgentStep(TenantScoped, Base):
    __tablename__ = "agent_steps"
    __table_args__ = (
        CheckConstraint(_in("decision", AGENT_DECISIONS), name="decision"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence"),
        Index("ix_agent_steps_case_id_id", "case_id", "id"),
    )
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), index=True)
    at = Column(DateTime, nullable=False, default=datetime.utcnow)
    tool = Column(String(64), nullable=False)            # tool key (agent registry)
    summary_ar = Column(Text, nullable=False)
    decision = Column(String(16), nullable=False)
    confidence = Column(Float, nullable=False)
    input_json = Column(JSON)
    output_json = Column(JSON)
    trace_id = Column(String(128))                       # Langfuse trace, when enabled
    case = relationship("Case")


class CaseEvent(TenantScoped, Base):
    __tablename__ = "case_events"
    __table_args__ = (
        CheckConstraint(_in("type", EVENT_TYPES), name="type"),
        Index("ix_case_events_case_id_id", "case_id", "id"),
    )
    id = Column(Integer, primary_key=True)               # sent as the SSE id (Last-Event-ID)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    at = Column(DateTime, nullable=False, default=datetime.utcnow)
    type = Column(String(16), nullable=False)
    payload_json = Column(JSON, nullable=False)
    # The API request that wrote the event (X-Request-ID), passed to Temporal by the relay as
    # a header so the worker's logs carry it; NULL for writes outside a request.
    request_id = Column(String(64), nullable=True)
