"""Shared FastAPI dependencies: DB session, token verification, signed-in principal."""
import logging
import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import log_context
from app.models import SessionLocal
from app.services.access import Principal, load_principal
from app.services.robot_clients import looks_like_robot_token
from app.services.users import IdentityError, sync_login
from app.tenancy import current_tenant

from .ratelimit import limit_failed_sign_in, limit_signed_in

log = logging.getLogger("balady_watch.api.auth")

bearer = HTTPBearer(auto_error=False, scheme_name="KeycloakBearer",
                    description="Keycloak access token (audience balady-api)")

UNAUTHENTICATED = "يجب تسجيل الدخول أولًا"
INVALID_TOKEN = "جلسة الدخول غير صالحة أو منتهية — سجّل الدخول مرة أخرى"  # nosec B105 - an Arabic message for the user, not a password
FORBIDDEN = "غير مسموح لك بتنفيذ هذه العملية"


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TokenError(Exception):
    """status 401 (bad token) or 503 (identity provider unreachable); Arabic message."""

    def __init__(self, message: str, status: int = 401) -> None:
        super().__init__(message)
        self.status = status


class TokenVerifier:
    """Verifies Keycloak access tokens: RS256 signature from the realm JWKS, issuer,
    audience, expiry. Roles in the token are ignored (authorization lives in the DB)."""

    def __init__(self, issuer: str, audience: str, jwks_url: str,
                 jwks_client: Any | None = None) -> None:
        self.issuer = issuer
        self.audience = audience
        self.jwks = jwks_client or jwt.PyJWKClient(jwks_url, cache_jwk_set=True,
                                                   lifespan=300, timeout=5)

    def verify(self, token: str) -> dict[str, Any]:
        try:
            key = self.jwks.get_signing_key_from_jwt(token)
        except jwt.PyJWKClientConnectionError:
            log.exception("JWKS fetch failed")
            raise TokenError("خدمة تسجيل الدخول غير متاحة حاليًا — حاول بعد قليل", 503) from None
        except (jwt.PyJWKClientError, jwt.InvalidTokenError):
            raise TokenError(INVALID_TOKEN) from None
        try:
            claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=self.audience,
                                issuer=self.issuer, leeway=10,
                                options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except jwt.InvalidTokenError:
            raise TokenError(INVALID_TOKEN) from None
        if claims.get("typ", "Bearer") != "Bearer":   # reject ID/refresh tokens
            raise TokenError(INVALID_TOKEN)
        return claims


@lru_cache(maxsize=1)
def _default_verifier() -> TokenVerifier:
    realm = os.getenv("KEYCLOAK_REALM", "deraah")
    # Server-side calls use 127.0.0.1 (no IPv6 stall on Windows); the issuer is what
    # Keycloak writes into tokens (KC_HOSTNAME in infra/docker-compose.yml).
    base = os.getenv("KEYCLOAK_URL", "http://127.0.0.1:8180").rstrip("/")
    return TokenVerifier(
        issuer=os.getenv("KEYCLOAK_ISSUER", f"http://localhost:8180/realms/{realm}"),
        audience=os.getenv("KEYCLOAK_AUDIENCE", "balady-api"),
        jwks_url=f"{base}/realms/{realm}/protocol/openid-connect/certs",
    )


def get_verifier() -> TokenVerifier:
    return _default_verifier()


def verified_claims(request: Request,
                    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                    verifier: TokenVerifier = Depends(get_verifier)) -> dict[str, Any]:
    """The claims of the caller's access token, verified by TokenVerifier (signature, issuer,
    audience, expiry): 401 without a token or for a bad one, 503 when Keycloak's keys cannot
    be fetched. FastAPI runs a dependency once per request, so get_principal and
    token_expiry share one verification. A refused token counts against the client address
    (api/ratelimit.py): 429 once a caller keeps trying."""
    if creds is None or creds.scheme.lower() != "bearer":
        limit_failed_sign_in(request)
        raise HTTPException(401, detail=UNAUTHENTICATED, headers={"WWW-Authenticate": "Bearer"})
    if looks_like_robot_token(creds.credentials):   # a batch robot's token: batch routes only
        limit_failed_sign_in(request)
        raise HTTPException(401, detail=INVALID_TOKEN, headers={"WWW-Authenticate": "Bearer"})
    try:
        return verifier.verify(creds.credentials)
    except TokenError as e:
        if e.status == 401:
            limit_failed_sign_in(request)
        headers = {"WWW-Authenticate": "Bearer"} if e.status == 401 else None
        raise HTTPException(e.status, detail=str(e), headers=headers) from None


def get_principal(request: Request, claims: dict[str, Any] = Depends(verified_claims),
                  db: Session = Depends(get_db)) -> Principal:
    """The signed-in caller (synced from the token), counted against their rate limit."""
    try:
        # One Keycloak realm per deployment for now: its users belong to DEFAULT_TENANT.
        user = sync_login(db, current_tenant(), claims)
    except IdentityError as e:
        db.rollback()
        raise HTTPException(403, detail=str(e)) from None
    log_context.bind(tenant_id=user.tenant_id, user_id=user.id)
    if not user.is_active:
        db.rollback()
        # Counted like anyone's calls: the refusal is audited (api/audit_denied.py), and a
        # suspended account must not fill the audit log.
        limit_signed_in(request, user.tenant_id, user.id)
        raise HTTPException(403, detail="هذا الحساب موقوف — تواصل مع مدير النظام")
    db.commit()
    principal = load_principal(db, user)
    limit_signed_in(request, principal.tenant_id, principal.user_id)
    return principal


def token_expiry(claims: dict[str, Any] | None = Depends(verified_claims)) -> datetime | None:
    """When the caller's access token expires (naive UTC), for long responses that must not
    outlive it. Read from the claims TokenVerifier verified (verified_claims), never from an
    unverified token: no claims or no usable `exp` gives None."""
    if claims is None:
        return None
    try:
        return datetime.fromtimestamp(float(claims["exp"]), tz=UTC).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def require(resource: str, action: str) -> Callable[..., Principal]:
    """Dependency: the user holds some role allowing <action> on <resource> (any scope).
    Endpoints then narrow to principal.branch_scope(...) or check principal.can(...)."""
    def _dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.can_any(resource, action):
            raise HTTPException(403, detail=FORBIDDEN)
        return principal
    return _dep


def require_global(resource: str, action: str) -> Callable[..., Principal]:
    """Dependency: a tenant-wide (global-scope) grant for <action> on <resource>."""
    def _dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.can(resource, action):
            raise HTTPException(403, detail=FORBIDDEN)
        return principal
    return _dep
