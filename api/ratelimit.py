"""Rate limits (AGENTS.md rule 8; docs/DECISIONS.md "Rate limiting").

Who is counted:
- a signed-in caller by (tenant, internal user id), checked in get_principal right after the
  token is verified, so the key can never come from a header the caller chose;
- an anonymous caller by the client address: a failed sign-in (no, bad or expired token), the
  tab beacon, and the robot callbacks (which also count per run and token);
- X-Forwarded-For is ignored unless the direct peer is listed in RATE_LIMIT_TRUSTED_PROXIES.

Over the limit: 429, `Retry-After` (seconds) and the Arabic ErrorOut shape. The algorithm and
the storage come from `limits` (moving window); the storage is `RATE_LIMIT_STORAGE`, memory
by default, so several API processes each count on their own (docs/DECISIONS.md).
"""
import hashlib
import math
import os
import time
from dataclasses import dataclass
from functools import lru_cache

from fastapi import HTTPException, Request
from limits import RateLimitItem, parse
from limits.storage import Storage, storage_from_string
from limits.strategies import MovingWindowRateLimiter

from .versioning import unversioned

RATE_LIMITED = "تجاوزت عدد الطلبات المسموح به؛ يُرجى المحاولة بعد قليل."
# The certificate uploads: one LLM extraction per call (the old route and the reviewed one).
LLM_PATHS = frozenset({"/licenses/upload", "/licenses/extract"})
IMPORT_PATH = "/imports/licenses"     # parsing a whole workbook: stricter than a plain write
ADMIN_PREFIX = "/admin/"


@dataclass(frozen=True)
class Limits:
    read: RateLimitItem               # GET, per user
    write: RateLimitItem              # POST/PUT/PATCH/DELETE, per user
    admin_write: RateLimitItem        # writes under /admin, per user
    llm_user: RateLimitItem           # certificate upload (LLM), per user
    llm_tenant: RateLimitItem         # certificate upload (LLM), per tenant
    imports: RateLimitItem            # Excel import preview, per user
    anonymous: RateLimitItem          # failed sign-ins, beacon, callbacks: per client address
    robot_callback: RateLimitItem     # per run and callback token
    robot_batch: RateLimitItem        # per robot client (batch robots, renewal v4 §g)


def _item(name: str, default: str) -> RateLimitItem:
    return parse(os.getenv(name) or default)


@lru_cache(maxsize=1)
def settings() -> Limits:
    """The limits from the environment (`limits` syntax: "10/minute", "100/day")."""
    return Limits(
        read=_item("RATE_LIMIT_READ", "300/minute"),
        write=_item("RATE_LIMIT_WRITE", "60/minute"),
        admin_write=_item("RATE_LIMIT_ADMIN_WRITE", "30/minute"),
        llm_user=_item("RATE_LIMIT_LLM_USER", "10/minute"),
        llm_tenant=_item("RATE_LIMIT_LLM_TENANT", "100/day"),
        imports=_item("RATE_LIMIT_IMPORT", "10/minute"),
        anonymous=_item("RATE_LIMIT_ANONYMOUS", "120/minute"),
        robot_callback=_item("RATE_LIMIT_ROBOT_CALLBACK", "120/minute"),
        robot_batch=_item("RATE_LIMIT_ROBOT_BATCH", "30/minute"),
    )


def enabled() -> bool:
    return os.getenv("RATE_LIMIT_ENABLED", "on").strip().lower() not in ("off", "0", "false")


class RateLimiter:
    """A moving-window limiter over a `limits` storage."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage
        self._limiter = MovingWindowRateLimiter(storage)

    def check(self, item: RateLimitItem, *key: str) -> None:
        """Count one request for `key`; 429 with Retry-After when it is over `item`."""
        if not enabled() or self._limiter.hit(item, *key):
            return
        reset = self._limiter.get_window_stats(item, *key).reset_time
        retry = max(1, math.ceil(reset - time.time()))
        raise HTTPException(429, detail=RATE_LIMITED, headers={"Retry-After": str(retry)})

    def reset(self) -> None:
        self.storage.reset()


@lru_cache(maxsize=1)
def limiter() -> RateLimiter:
    return RateLimiter(storage_from_string(os.getenv("RATE_LIMIT_STORAGE") or "memory://"))


def client_ip(request: Request) -> str:
    """The direct peer; X-Forwarded-For only behind a configured trusted proxy (the rightmost
    address that is not one of the proxies)."""
    peer = request.client.host if request.client else "unknown"
    trusted = {p.strip() for p in os.getenv("RATE_LIMIT_TRUSTED_PROXIES", "").split(",")
               if p.strip()}
    if peer not in trusted:
        return peer
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",")
            if h.strip()]
    return next((h for h in reversed(hops) if h not in trusted), peer)


def category(method: str, path: str) -> str:
    """The limit a signed-in request counts against."""
    path = unversioned(path)
    if method == "GET":
        return "read"
    if method == "POST" and path in LLM_PATHS:
        return "llm"
    if method == "POST" and path == IMPORT_PATH:
        return "imports"
    return "admin_write" if path.startswith(ADMIN_PREFIX) else "write"


def limit_signed_in(request: Request, tenant_id: str, user_id: int) -> None:
    """Called by get_principal once the caller is known."""
    s, lim, who = settings(), limiter(), (tenant_id, str(user_id))
    kind = category(request.method, request.url.path)
    if kind == "llm":
        lim.check(s.llm_user, "llm", *who)
        lim.check(s.llm_tenant, "llm-tenant", tenant_id)
        return
    lim.check(getattr(s, kind), kind, *who)


def limit_failed_sign_in(request: Request) -> None:
    """A request whose token is missing or refused counts against its client address."""
    limiter().check(settings().anonymous, "anonymous", client_ip(request))


def limit_anonymous(request: Request) -> None:
    """Dependency for a route without a Keycloak token (the tab beacon)."""
    limiter().check(settings().anonymous, "anonymous", client_ip(request))


def limit_robot_callback(request: Request) -> None:
    """Dependency for the robot callbacks: per client address, then per run and token (a
    hash, never the token), so a stranger's bad tokens do not use up the robot's own count."""
    limit_anonymous(request)
    token = request.headers.get("authorization", "")
    digest = hashlib.sha256(token.encode()).hexdigest()[:16]
    run = str(request.path_params.get("run_id", ""))
    limiter().check(settings().robot_callback, "robot-callback", run, digest)


def limit_robot_batch(client_id: int) -> None:
    """A batch robot's calls, once its token is known: per robot client (never the token)."""
    limiter().check(settings().robot_batch, "robot-batch", str(client_id))
