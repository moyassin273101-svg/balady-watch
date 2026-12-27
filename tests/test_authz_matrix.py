"""Rule 12 (AGENTS.md "Security non-negotiables"): unauthorized-access scenarios, for every
route x every role in app.authz.ROLES, plus no token, an expired token, an inactive user and a
user without any role.

The expected answer is derived from the route's guard and app.authz.POLICY, never copied by
hand: a denied caller gets 401 (not signed in) or 403; an allowed one gets past the guard
(anything but 401/403, and never a 500). Paths carry ids no row has, so an allowed call
usually ends in 404/422: the point is who gets past the guard, not what the endpoint does.
"""
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.deps import INVALID_TOKEN, TokenError, get_verifier
from api.main import app
from app.authz import ROLES, role_allows
from app.models import User
from app.tenancy import DEFAULT_TENANT_ID
from tests.authz_routes import PUBLIC, Endpoint, Guard, endpoints, strongest
from tests.conftest import FakeVerifier, auth

ROUTES = [e for e in endpoints(app) if e.key not in PUBLIC]
NO_ROLE = "norole@matrix.test"
INACTIVE = "inactive@matrix.test"


def role_user(role: str) -> str:
    return f"{role}@matrix.test"


class MatrixVerifier(FakeVerifier):
    """"t:<email>" is valid; "expired:<email>" fails as the real verifier fails an expired
    token (TokenError, 401). The real expiry check is in tests/test_auth_tokens.py."""

    def verify(self, token: str) -> dict[str, object]:
        if token.startswith("expired:"):
            raise TokenError(INVALID_TOKEN)
        return super().verify(token)


@pytest.fixture
def matrix(api_client: TestClient, session: Session, grant,  # noqa: ANN001
           monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """One global grant per role, a user with no role, and an inactive admin. An allowed
    caller of an open-ended stream (/rpa/console/stream) gets a stream that ends at once:
    the guard's answer is what is checked, not the stream."""
    monkeypatch.setenv("SSE_MAX_SECONDS", "0")
    for role in ROLES:
        grant(role_user(role), role)
    grant(INACTIVE, "admin")
    grant(NO_ROLE, "viewer")
    from app.models import UserRole
    no_role = session.query(User).filter_by(tenant_id=DEFAULT_TENANT_ID, email=NO_ROLE).one()
    session.query(UserRole).filter_by(user_id=no_role.id).delete()
    session.query(User).filter_by(tenant_id=DEFAULT_TENANT_ID, email=INACTIVE).one() \
        .is_active = False
    session.commit()
    app.dependency_overrides[get_verifier] = MatrixVerifier
    yield api_client


def expected_allowed(guard: Guard, role: str | None) -> bool:
    """Whether a user holding `role` (global scope; None = no role) gets past the guard."""
    if guard.kind == "principal":
        return True
    return role is not None and role_allows(role, guard.resource, guard.action)


def call(client: TestClient, e: Endpoint, headers: dict[str, str]) -> int:
    kwargs: dict = {"headers": headers}
    if e.method in ("POST", "PUT", "PATCH"):
        kwargs["json"] = {}                       # parses; validation comes after the guard
    return client.request(e.method, e.sample_path(), **kwargs).status_code


SUBJECTS: list[tuple[str, str | None, dict[str, str]]] = [
    *[(role, role, auth(role_user(role))) for role in ROLES],
    ("no-role", None, auth(NO_ROLE)),
]


@pytest.mark.parametrize("e", ROUTES, ids=lambda e: f"{e.method} {e.path}")
def test_route_x_role(matrix: TestClient, e: Endpoint) -> None:
    guard = strongest(e.route)
    assert guard is not None
    wrong: list[str] = []
    for name, role, headers in SUBJECTS:
        status = call(matrix, e, headers)
        if expected_allowed(guard, role):
            if status in (401, 403) or status >= 500:
                wrong.append(f"{name}: allowed by POLICY, got {status}")
        elif status != 403:
            wrong.append(f"{name}: denied by POLICY, got {status}")
    for name, headers, want in (("no token", {}, 401),
                                ("expired token", {"Authorization": "Bearer expired:x@y.z"}, 401),
                                ("inactive user", auth(INACTIVE), 403)):
        status = call(matrix, e, headers)
        if status != want:
            wrong.append(f"{name}: expected {want}, got {status}")
    assert not wrong, f"{e.method} {e.path} ({guard}):\n  " + "\n  ".join(wrong)


def test_matrix_size() -> None:
    """Reported in the PR: routes x (roles + no role + no token + expired + inactive)."""
    assert len(ROUTES) >= 37
