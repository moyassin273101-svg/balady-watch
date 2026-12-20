"""Email task links (DESIGN §10): `{WEB_BASE_URL}/tasks/open?token=...`. The web app asks
the user to sign in as usual, then calls POST /task-links/resolve with the token. A link is
bound to the email's recipient, expires after TASK_LINK_DAYS, and works once; a forwarded
email is of no use to anyone else. Only the token's SHA-256 is stored.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Notification
from app.services import audit
from app.services.access import Principal
from app.services.mailer import token_hash
from app.timeutil import utc_now


class TaskLinkError(Exception):
    """Arabic message and the HTTP status."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message, self.status = message, status


@dataclass(frozen=True)
class Resolved:
    task_id: int
    case_id: int


def resolve(session: Session, principal: Principal, token: str,
            now: datetime | None = None) -> Resolved:
    """The task of a link, for its recipient only; the link is used up. Commits."""
    at = now or utc_now()
    row = session.scalars(select(Notification).where(
        Notification.tenant_id == principal.tenant_id,
        Notification.token_hash == token_hash(token or ""))).first() if token else None
    if row is None:
        raise TaskLinkError("الرابط غير صالح", 404)
    if row.user_id != principal.user_id:
        raise TaskLinkError("هذا الرابط مُرسَل إلى شخص آخر — افتح مهامك من صندوق «مهامي»", 403)
    if row.token_expires_at is None or row.token_expires_at <= at:
        raise TaskLinkError("انتهت صلاحية الرابط — افتح المهمة من صندوق «مهامي»", 410)
    used = session.execute(update(Notification).where(
        Notification.id == row.id, Notification.token_used_at.is_(None))
        .values(token_used_at=at)).rowcount
    if not used:
        session.rollback()
        raise TaskLinkError("استُخدم هذا الرابط من قبل — افتح المهمة من صندوق «مهامي»", 410)
    task = row.task
    if not principal.can("cases", "read", task.case.asset.branch_id):
        session.rollback()
        raise TaskLinkError("الرابط غير صالح", 404)
    audit.record(session, principal.tenant_id, audit.actor_of(principal), "task_link.use",
                 "task", task.id, after={"case_id": task.case_id, "notification_id": row.id})
    session.commit()
    return Resolved(task.id, task.case_id)
