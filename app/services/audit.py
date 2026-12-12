"""Audit log writes. Rows are append-only (DB triggers); callers commit.

A row says who (actor: an email, or "cli", "system", "robot", "agent"), what (action,
entity, entity_id, before/after), in which tenant, when (`at`, UTC), how it ended (outcome)
and in which request (request_id, taken from the request's log fields: the API call, or
in the worker the call that woke the case workflow). Coverage: docs/AUDIT.md.
"""
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import log_context
from app.models import AuditLog, User

log = logging.getLogger("balady_watch.audit")

OUTCOMES: tuple[str, ...] = ("success", "denied", "failed")
DENIED_ACTION = "access.denied"


@dataclass(frozen=True)
class Actor:
    """Who made a change: a signed-in user, the CLI, or the system (e.g. first login)."""
    label: str                      # email, "cli", "system", "robot" or "agent"
    user_id: int | None = None


CLI = Actor("cli")
SYSTEM = Actor("system")            # the engine, the daily check, timeouts
ROBOT = Actor("robot")              # a robot's callback (authenticated by the run's token)
AGENT = Actor("agent")              # the Renewal Agent, through app/services/agent_checks.py


class _SignedIn(Protocol):
    email: str
    user_id: int


def actor_of(principal: _SignedIn) -> Actor:
    return Actor(principal.email, principal.user_id)


def record(session: Session, tenant_id: str, actor: Actor, action: str, entity: str,
           entity_id: object | None = None, before: dict[str, Any] | None = None,
           after: dict[str, Any] | None = None, outcome: str = "success") -> AuditLog:
    if outcome not in OUTCOMES:
        raise ValueError(f"unknown audit outcome: {outcome}")
    row = AuditLog(tenant_id=tenant_id, actor=actor.label, actor_user_id=actor.user_id,
                   action=action, entity=entity,
                   entity_id=None if entity_id is None else str(entity_id),
                   before=before, after=after, outcome=outcome,
                   request_id=log_context.request_id())
    session.add(row)
    return row


def record_denied(session: Session, tenant_id: str, user_id: int, entity: str,
                  entity_id: object | None, after: dict[str, Any]) -> AuditLog | None:
    """A signed-in user was refused (403): one `access.denied` row under their name.
    Commits (the refused request's own transaction is already rolled back). None when the
    user is not in the tenant."""
    user = session.scalars(select(User).where(User.tenant_id == tenant_id,
                                              User.id == user_id)).first()
    if user is None:
        return None
    row = record(session, tenant_id, Actor(user.email, user.id), DENIED_ACTION, entity,
                 entity_id, after=after, outcome="denied")
    session.commit()
    return row


def page(session: Session, tenant_id: str, limit: int, cursor: int | None = None
         ) -> tuple[list[AuditLog], int | None]:
    """Newest first: rows older than `cursor` (a row id), and the cursor of the next page
    (None on the last one). Keyset pagination: a page costs the same however deep it is,
    and new rows never shift it."""
    q = select(AuditLog).where(AuditLog.tenant_id == tenant_id)
    if cursor is not None:
        q = q.where(AuditLog.id < cursor)
    rows = list(session.scalars(q.order_by(AuditLog.id.desc()).limit(limit + 1)).all())
    more = len(rows) > limit
    rows = rows[:limit]
    return rows, rows[-1].id if more and rows else None
