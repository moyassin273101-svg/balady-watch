"""Sends the queued task emails (the notifications outbox), run by the worker
(`python cli.py worker`) every MAIL_POLL_SECONDS. Development sends to Mailpit
(SMTP_HOST/SMTP_PORT, inbox http://localhost:8025).

The link token is made here, right before sending: only its SHA-256 is stored, the raw
token lives in the email only (CLAUDE.md "Tokens"). A failed send is retried up to
MAIL_MAX_ATTEMPTS times, then the row is `failed` (its error is the exception type only).
A task that is no longer open is not emailed about.
"""
import hashlib
import os
import secrets
import smtplib
from collections.abc import Callable
from datetime import date, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OPEN_TASK_STATES, Notification
from app.services.email_render import Email, render

MAX_ATTEMPTS = 5
BATCH = 50
Sender = Callable[[str, Email], None]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_days() -> int:
    try:
        return max(1, int(os.getenv("TASK_LINK_DAYS", "7")))
    except ValueError:
        return 7


def web_base_url() -> str:
    return os.getenv("WEB_BASE_URL", "http://localhost:3000").rstrip("/")


def smtp_send(to: str, email: Email) -> None:
    """One email over SMTP (STARTTLS and login only when configured)."""
    msg = EmailMessage()
    msg["Subject"], msg["To"] = email.subject, to
    msg["From"] = os.getenv("SMTP_FROM", "Balady Watch <no-reply@balady-watch.local>")
    msg.set_content(email.text)
    msg.add_alternative(email.html, subtype="html")
    host = os.getenv("SMTP_HOST", "127.0.0.1")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "1025")), timeout=10) as smtp:
        if os.getenv("SMTP_STARTTLS", "").lower() in ("1", "true", "yes"):
            smtp.starttls()
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def send_pending(session: Session, now: datetime | None = None, send: Sender | None = None,
                 today: date | None = None) -> int:
    """Send up to BATCH queued emails, oldest first; each is committed on its own.
    Returns how many were sent. `send` defaults to SMTP (smtp_send)."""
    at = now or datetime.utcnow()
    send = send or smtp_send
    rows = session.scalars(select(Notification).where(Notification.status == "queued")
                           .order_by(Notification.id).limit(BATCH)).all()
    sent = 0
    for row in rows:
        sent += _send_one(session, row, at, send, today or at.date())
        session.commit()
    return sent


def _send_one(session: Session, row: Notification, at: datetime, send: Sender,
              today: date) -> int:
    if row.task.state not in OPEN_TASK_STATES:
        row.status, row.error = "failed", "TASK_CLOSED"
        return 0
    token = secrets.token_urlsafe(32)
    expires = at + timedelta(days=link_days())
    link = f"{web_base_url()}/tasks/open?token={token}"
    try:
        email = render(row, link, expires, today)
        send(row.user.email, email)
    except Exception as e:  # noqa: BLE001 - any SMTP/render failure is retried
        row.attempts = (row.attempts or 0) + 1
        row.error = type(e).__name__[:500]
        if row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
        return 0
    row.status, row.sent_at, row.subject = "sent", at, email.subject
    row.token_hash, row.token_expires_at, row.error = token_hash(token), expires, None
    row.attempts = (row.attempts or 0) + 1
    return 1
