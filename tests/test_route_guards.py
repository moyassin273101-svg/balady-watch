"""Rules 2 and 3 (AGENTS.md "Security non-negotiables"): the backend checks authorization on
every operation. Every route depends on require()/require_global()/get_principal, except the
explicit PUBLIC list, whose routes authenticate with their own token.

A new route without a guard fails here, before review.
"""
import pytest
from fastapi.testclient import TestClient

from api.main import app
from tests.authz_routes import MISSING_ID, PUBLIC, endpoints, guards

ENDPOINTS = endpoints(app)


def test_the_route_walk_sees_the_whole_api() -> None:
    """Guards against a FastAPI change that would make the walk below see nothing."""
    assert len(ENDPOINTS) >= 40
    paths = {e.path for e in ENDPOINTS}
    assert paths >= {"/me", "/cases/{case_id}", "/admin/users", "/rpa/runs/{run_id}/result"}
    assert paths >= {f"/api/v1{p}" for p in ("/me", "/cases/{case_id}", "/admin/users",
                                             "/rpa/runs/{run_id}/result")}


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=lambda e: f"{e.method} {e.path}")
def test_every_route_is_guarded_or_explicitly_public(endpoint) -> None:  # noqa: ANN001
    found = guards(endpoint.route)
    if endpoint.key in PUBLIC:
        assert not found, f"{endpoint.key} is guarded now: remove it from PUBLIC"
    else:
        assert found, (f"{endpoint.method} {endpoint.path} has no require()/require_global()/"
                       "get_principal dependency. Add one, or (only for a route with its own "
                       "token check) add it to PUBLIC in tests/authz_routes.py with the reason.")


def test_every_public_entry_is_a_real_route() -> None:
    assert set(PUBLIC) <= {e.key for e in ENDPOINTS}


CALLBACKS = [
    ("steps", {"data": {"meta": '{"step_key": "login", "status": "ok"}'}}),
    ("files", {"data": {"kind": "license"}, "files": {"file": ("a.pdf", b"%PDF-1.4")}}),
    ("result", {"json": {"status": "done"}}),
]


PREFIXES = pytest.mark.parametrize("prefix", ["", "/api/v1"], ids=["alias", "v1"])


@PREFIXES
@pytest.mark.parametrize(("step", "body"), CALLBACKS, ids=[c[0] for c in CALLBACKS])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-the-token"}],
                         ids=["no-token", "wrong-token"])
def test_the_robot_callbacks_refuse_a_caller_without_the_run_token(
        api_client: TestClient, step: str, body: dict, headers: dict[str, str],
        prefix: str) -> None:
    r = api_client.post(f"{prefix}/rpa/runs/{MISSING_ID}/{step}", headers=headers, **body)
    assert r.status_code == 401, r.text


@PREFIXES
def test_abandon_refuses_a_caller_without_the_launch_token(api_client: TestClient,
                                                           prefix: str) -> None:
    url = f"{prefix}/robot-runs/{MISSING_ID}/abandon"
    r = api_client.post(url, content=b'{"token": "nope"}', headers={"Content-Type": "text/plain"})
    assert r.status_code in (403, 404), r.text
    r = api_client.post(url, content=b"{}",
                        headers={"Content-Type": "text/plain"})
    assert r.status_code == 422, r.text
