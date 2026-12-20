"""Sends the queued task emails (the notifications outbox), run by the worker
(`python cli.py worker`) every MAIL_POLL_SECONDS. Development sends to Mailpit
(SMTP_HOST/SMTP_PORT, inbox http://localhost:8025).

The link token is made here, right before sending: only its SHA-256 is stored, the raw
token lives in the email only (CLAUDE.md "Tokens"). A failed send is retried up to
MAIL_MAX_ATTEMPTS times, then the row is `failed` (its error is the exception type only).
A task that is no longer open is not emailed about (`cancelled`). Each row is claimed with
one atomic UPDATE (`sending`) before the SMTP call, so two workers never send the same
email. The link's hash is committed before the SMTP call, so a delivered email always has a
working link; a pass that dies after its claim leaves the row to be taken again after
CLAIM_MINUTES: sent then if it had no link yet, else marked `sent` (UNCONFIRMED) and never
sent twice.
"""
import hashlib
import os
import secrets
import smtplib
import ssl
from collections.abc import Callable
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.models import OPEN_TASK_STATES, Notification
from app.services.email_render import Email, render
from app.timeutil import riyadh_date, utc_now

MAX_ATTEMPTS = 5
BATCH = 50
CLAIM_MINUTES = 10              # a pass that claimed a row and died; another may take it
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
            smtp.starttls(context=ssl.create_default_context())   # verify the server
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def send_pending(session: Session, now: datetime | None = None, send: Sender | None = None,
                 today: date | None = None) -> int:
    """Send up to BATCH queued emails, oldest first; each is committed on its own.
    Returns how many were sent. `send` defaults to SMTP (smtp_send)."""
    at = now or utc_now()
    send = send or smtp_send
    ids = session.scalars(select(Notification.id).where(_claimable(at))
                          .order_by(Notification.id).limit(BATCH)).all()
    sent = 0
    for row_id in ids:
        claimed = session.execute(update(Notification).where(
            Notification.id == row_id, _claimable(at))
            .values(status="sending", claimed_at=at)).rowcount
        session.commit()                  # the claim is visible before the slow SMTP call
        if not claimed:
            continue                      # another mailer pass took it
        row = session.get(Notification, row_id)
        sent += _send_one(session, row, at, send, today or riyadh_date(at))
        session.commit()
    return sent


def _claimable(at: datetime):  # noqa: ANN202 - a SQL condition
    stale = at - timedelta(minutes=CLAIM_MINUTES)
    return or_(Notification.status == "queued",
               and_(Notification.status == "sending", Notification.claimed_at < stale))


def _send_one(session: Session, row: Notification, at: datetime, send: Sender,
              today: date) -> int:
    if row.task.state not in OPEN_TASK_STATES:
        row.status = "cancelled"                 # the task closed before the email went out
        return 0
    if row.token_hash is not None:
        # A pass stored this link and died during or right after the SMTP call: the email
        # probably went out with that link. Not sent again, so its link stays valid.
        row.status, row.error = "sent", "UNCONFIRMED"
        return 0
    token = secrets.token_urlsafe(32)
    expires = at + timedelta(days=link_days())
    try:
        email = render(row, task_url(token), task_url(token, "complete"), expires, today)
    except Exception as e:  # noqa: BLE001 - a template bug must not stop the queue
        return _failed(row, e)
    row.token_hash, row.token_expires_at = token_hash(token), expires
    session.commit()                             # any delivered email has a working link
    try:
        send(row.user.email, email)
    except Exception as e:  # noqa: BLE001 - any SMTP failure is retried
        row.token_hash = row.token_expires_at = None
        return _failed(row, e)
    row.status, row.sent_at, row.subject, row.error = "sent", at, email.subject, None
    row.attempts = (row.attempts or 0) + 1
    return 1


def _failed(row: Notification, error: Exception) -> int:
    row.attempts = (row.attempts or 0) + 1
    row.error = type(error).__name__[:500]
    row.status = "failed" if row.attempts >= MAX_ATTEMPTS else "queued"
    return 0


def task_url(token: str, action: str | None = None) -> str:
    query = {"token": token, **({"action": action} if action else {})}
    return f"{web_base_url()}/tasks/open?{urlencode(query)}"
