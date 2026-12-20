"""Robot clients (renewal v4 design §g): the tokens of the daily batch robots.

- A token is `bwr_` + 32 random bytes (URL-safe). Only its SHA-256 is stored; the token is
  returned once, by create() and rotate(), and never logged or audited.
- One client reaches one tenant (its row's) and the batch actions listed on it, until it
  expires (at most MAX_DAYS after issue) or is revoked.
- authenticate() is the only way in: an unknown, revoked or expired token is 401; an action
  the client does not hold is 403. Refusals of a known client are audited under its key.

Callers: the admin routes (api/admin_robot_clients.py, robots:manage), the CLI
(cli_robot_clients.py) and the batch routes' dependency (api/batch.py).
"""
import hashlib
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BATCH_ACTIONS, RobotClient
from app.services import audit
from app.timeutil import utc_now

log = logging.getLogger("balady_watch.robot_clients")

TOKEN_PREFIX = "bwr_"  # nosec B105 - the token's public prefix, not a secret
MAX_DAYS = 365
_KEY = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
MAX_NAME = 200

UNKNOWN_AR = "رمز الروبوت غير صالح أو منتهٍ أو ملغى"
NOT_ALLOWED_AR = "هذا الروبوت غير مسموح له بهذا الإجراء"
NOT_FOUND_AR = "عميل الروبوت غير موجود"


class RobotClientError(Exception):
    """A refused robot-client action: Arabic message and the HTTP status."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message, self.status = message, status


@dataclass(frozen=True)
class Issued:
    """A client and its token in clear: shown once, then only the hash remains."""
    client: RobotClient
    token: str


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def looks_like_robot_token(token: str | None) -> bool:
    """True for a robot client token (by its prefix): user routes refuse it at once."""
    return bool(token) and str(token).startswith(TOKEN_PREFIX)


def _new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def _actions(actions: list[str]) -> list[str]:
    chosen = sorted(set(actions or []))
    if not chosen or any(a not in BATCH_ACTIONS for a in chosen):
        raise RobotClientError("اختر إجراءً واحدًا على الأقل من إجراءات روبوتات الدفعة", 422)
    return chosen


def _expiry(days: int, now: datetime) -> datetime:
    if not 1 <= days <= MAX_DAYS:
        raise RobotClientError(f"مدة الصلاحية من يوم واحد إلى {MAX_DAYS} يومًا", 422)
    return now + timedelta(days=days)


def _view(c: RobotClient) -> dict[str, object]:
    """What audit rows keep about a client (never the token or its hash)."""
    return {"key": c.key, "actions": list(c.actions or []), "is_active": c.is_active,
            "expires_at": c.expires_at.isoformat() if c.expires_at else None}


def get_client(session: Session, tenant_id: str, key: str) -> RobotClient:
    client = session.scalars(select(RobotClient).where(
        RobotClient.tenant_id == tenant_id, RobotClient.key == key)).first()
    if client is None:
        raise RobotClientError(NOT_FOUND_AR, 404)
    return client


def list_clients(session: Session, tenant_id: str) -> list[RobotClient]:
    return list(session.scalars(select(RobotClient).where(
        RobotClient.tenant_id == tenant_id).order_by(RobotClient.key)))


def create(session: Session, tenant_id: str, actor: audit.Actor, *, key: str,
           display_name_ar: str, actions: list[str], days: int = MAX_DAYS,
           now: datetime | None = None) -> Issued:
    """A new client and its token (shown once). Flushes; the caller commits."""
    at = now or utc_now()
    name = (display_name_ar or "").strip()
    if not _KEY.match(key or ""):
        raise RobotClientError("المفتاح بحروف إنجليزية صغيرة وأرقام و_ (من 2 إلى 64)", 422)
    if not name or len(name) > MAX_NAME:
        raise RobotClientError("اكتب اسمًا للروبوت (حتى 200 حرف)", 422)
    token = _new_token()
    client = RobotClient(tenant_id=tenant_id, key=key, display_name_ar=name,
                         token_hash=token_hash(token), actions=_actions(actions),
                         is_active=True, expires_at=_expiry(days, at),
                         created_by=actor.user_id, created_at=at)
    session.add(client)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError:
        raise RobotClientError("هذا المفتاح مستخدم لروبوت آخر", 409) from None
    audit.record(session, tenant_id, actor, "robot_client.create", "robot_client", client.id,
                 after=_view(client))
    return Issued(client, token)


def rotate(session: Session, tenant_id: str, actor: audit.Actor, key: str,
           days: int = MAX_DAYS, now: datetime | None = None) -> Issued:
    """A new token for an active client; the old one stops working at once. Flushes."""
    at = now or utc_now()
    client = get_client(session, tenant_id, key)
    if not client.is_active:
        raise RobotClientError("هذا الروبوت ملغى؛ أنشئ عميلًا جديدًا", 409)
    before = _view(client)
    token = _new_token()
    client.token_hash, client.expires_at, client.rotated_at = (
        token_hash(token), _expiry(days, at), at)  # type: ignore[assignment]  # untyped Column (mypy baseline)
    session.flush()
    audit.record(session, tenant_id, actor, "robot_client.rotate", "robot_client", client.id,
                 before=before, after=_view(client))
    return Issued(client, token)


def revoke(session: Session, tenant_id: str, actor: audit.Actor, key: str,
           now: datetime | None = None) -> RobotClient:
    """The client's token stops working for good. Flushes."""
    client = get_client(session, tenant_id, key)
    if not client.is_active:
        raise RobotClientError("هذا الروبوت ملغى بالفعل", 409)
    before = _view(client)
    client.is_active, client.revoked_at = False, now or utc_now()  # type: ignore[assignment]  # untyped Column (mypy baseline)
    session.flush()
    audit.record(session, tenant_id, actor, "robot_client.revoke", "robot_client", client.id,
                 before=before, after=_view(client))
    return client


def authenticate(session: Session, token: str | None, action: str,
                 now: datetime | None = None) -> RobotClient:
    """The active, unexpired client of this token, allowed `action`. Commits the use (and
    the audit row of a refused known client)."""
    at = now or utc_now()
    if not looks_like_robot_token(token):
        raise RobotClientError(UNKNOWN_AR, 401)
    client = session.scalars(select(RobotClient).where(
        RobotClient.token_hash == token_hash(str(token)))).first()
    if client is None:
        log.warning("robot client call with an unknown token refused")
        raise RobotClientError(UNKNOWN_AR, 401)
    reason = ("revoked" if not client.is_active else "expired" if client.expires_at <= at
              else "action" if action not in (client.actions or []) else None)
    if reason is not None:
        _refused(session, client, action, reason)
        raise RobotClientError(NOT_ALLOWED_AR if reason == "action" else UNKNOWN_AR,
                               403 if reason == "action" else 401)
    client.last_used_at = at  # type: ignore[assignment]  # untyped Column (mypy baseline)
    session.commit()
    return client


def _refused(session: Session, client: RobotClient, action: str, reason: str) -> None:
    log.warning("robot client %s refused (%s) for %s", client.key, reason, action)
    audit.record(session, client.tenant_id, audit.Actor(f"robot_client:{client.key}"),
                 "robot_client.refused", "robot_client", client.id,
                 after={"action": action, "reason": reason}, outcome="denied")
    session.commit()
