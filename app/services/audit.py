"""Audit log writes. Rows are append-only (DB triggers); callers commit."""
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


@dataclass(frozen=True)
class Actor:
    """Who made a change: a signed-in user, the CLI, or the system (e.g. first login)."""
    label: str                      # email, "cli" or "system"
    user_id: int | None = None


CLI = Actor("cli")
SYSTEM = Actor("system")


def record(session: Session, tenant_id: str, actor: Actor, action: str, entity: str,
           entity_id: object | None = None, before: dict[str, Any] | None = None,
           after: dict[str, Any] | None = None) -> AuditLog:
    row = AuditLog(tenant_id=tenant_id, actor=actor.label, actor_user_id=actor.user_id,
                   action=action, entity=entity,
                   entity_id=None if entity_id is None else str(entity_id),
                   before=before, after=after)
    session.add(row)
    return row
