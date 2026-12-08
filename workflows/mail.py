"""The worker's mail loop: sends the queued task emails (app.services.mailer) every
MAIL_POLL_SECONDS (default 10). SMTP is blocking, so each pass runs in a thread. A failing
pass (DB or SMTP down) is logged and retried on the next one."""
import asyncio
import logging
import os
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.services import mailer

log = logging.getLogger(__name__)


def poll_seconds() -> float:
    try:
        return max(1.0, float(os.getenv("MAIL_POLL_SECONDS", "10")))
    except ValueError:
        return 10.0


def send_once(sessions: Callable[[], Session] = SessionLocal) -> int:
    with sessions() as session:
        return mailer.send_pending(session)


async def run(stop: asyncio.Event, sessions: Callable[[], Session] = SessionLocal) -> None:
    while not stop.is_set():
        try:
            sent = await asyncio.to_thread(send_once, sessions)
            if sent:
                log.info("sent %s task email(s)", sent)
        except Exception:
            log.exception("mail pass failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=poll_seconds())
        except TimeoutError:
            pass
