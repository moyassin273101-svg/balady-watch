"""Task emails (DESIGN §5, §9 notifications; P2.5).

A notification is queued in the transaction of the task change (an outbox, like
case_events) and sent later by the worker's mailer (app/services/mailer.py). The link token
is made when the email is sent, so only its SHA-256 is ever stored: the raw token exists in
the email alone. A link is bound to the recipient, expires, and works once
(POST /task-links/resolve, with the recipient's own Keycloak login).
"""
from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.tenancy import TenantScoped

# assigned: a task is yours; reminder: 50% of the SLA; overdue: 100% (assignee and their
# manager); escalated: 150% or returned twice (licensing manager); returned: the agent sent
# your work back; nafath: approve the robot's Nafath request now.
NOTIFY_KINDS: tuple[str, ...] = ("assigned", "reminder", "overdue", "escalated", "returned",
                                 "nafath")
# sending: claimed by one mailer pass (claimed_at); a claim older than a few minutes
# belongs to a pass that died and is taken again.
# cancelled: not sent because the task closed first.
NOTIFY_STATUSES: tuple[str, ...] = ("queued", "sending", "sent", "failed", "cancelled")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Notification(TenantScoped, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(_in("kind", NOTIFY_KINDS), name="kind"),
        CheckConstraint(_in("status", NOTIFY_STATUSES), name="status"),
        Index("ix_notifications_status_id", "status", "id"),     # the mailer's queue
    )
    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    subject = Column(String(300))                         # set when sent
    token_hash = Column(String(64), unique=True)          # SHA-256 of the link token
    token_expires_at = Column(DateTime)
    token_used_at = Column(DateTime)
    error = Column(String(500))
    claimed_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    sent_at = Column(DateTime)

    task = relationship("Task")
    user = relationship("User")
