"""Rate limits (api/ratelimit.py, AGENTS.md rule 8).

A signed-in caller counts per (tenant, user), whatever the path (alias or /api/v1); an
anonymous one per client address, which a header cannot change unless the peer is a
configured trusted proxy. Over the limit: 429 + Retry-After + the Arabic ErrorOut shape.
"""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.errors import ErrorOut
from api.main import app
from api.ratelimit import RATE_LIMITED, category, client_ip, limit_signed_in, settings
from tests.conftest import auth

ALICE, BOB = "alice@deraah.test", "bob@deraah.test"


def _limits(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name, value in values.items():
        monkeypatch.setenv(f"RATE_LIMIT_{name.upper()}", value)
    settings.cache_clear()


def _assert_limited(r) -> None:  # noqa: ANN001
    assert r.status_code == 429, r.text
    assert int(r.headers["Retry-After"]) >= 1
    assert ErrorOut.model_validate(r.json()).detail == RATE_LIMITED


def _request(method: str, path: str, peer: str = "10.0.0.5",
             headers: dict[str, str] | None = None) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": method, "path": path, "headers": raw,
                    "client": (peer, 1234), "query_string": b""})


def test_a_signed_in_user_is_limited_on_both_paths_together(
        api_client: TestClient, grant, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    grant(ALICE, "viewer")
    _limits(monkeypatch, read="2/minute")
    assert api_client.get("/api/v1/regions", headers=auth(ALICE)).status_code == 200
    assert api_client.get("/regions", headers=auth(ALICE)).status_code == 200
    _assert_limited(api_client.get("/api/v1/me", headers=auth(ALICE)))


def test_each_user_has_their_own_counter(api_client: TestClient, grant,  # noqa: ANN001
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    grant(ALICE, "viewer")
    grant(BOB, "viewer")
    _limits(monkeypatch, read="1/minute")
    assert api_client.get("/api/v1/me", headers=auth(ALICE)).status_code == 200
    _assert_limited(api_client.get("/api/v1/me", headers=auth(ALICE)))
    assert api_client.get("/api/v1/me", headers=auth(BOB)).status_code == 200


def test_reads_and_writes_count_separately(api_client: TestClient, grant,  # noqa: ANN001
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    grant(ALICE, "viewer")
    _limits(monkeypatch, read="1/minute", write="5/minute")
    assert api_client.get("/api/v1/me", headers=auth(ALICE)).status_code == 200
    r = api_client.post("/api/v1/task-links/resolve", headers=auth(ALICE), json={"token": "x"})
    assert r.status_code != 429, r.text


def test_the_llm_upload_is_limited_per_user_and_per_tenant(
        monkeypatch: pytest.MonkeyPatch) -> None:
    _limits(monkeypatch, llm_user="2/minute", llm_tenant="3/day")
    upload = _request("POST", "/api/v1/licenses/upload")
    limit_signed_in(upload, "deraah", 1)
    limit_signed_in(upload, "deraah", 1)
    with pytest.raises(HTTPException) as user_over:
        limit_signed_in(upload, "deraah", 1)
    assert user_over.value.status_code == 429
    limit_signed_in(upload, "deraah", 2)              # third upload of the tenant: allowed
    with pytest.raises(HTTPException) as tenant_over:
        limit_signed_in(upload, "deraah", 3)          # a fresh user, but the tenant is done
    assert tenant_over.value.status_code == 429
    limit_signed_in(upload, "other-tenant", 3)        # another tenant counts on its own


def test_a_caller_without_a_valid_token_is_limited_by_address(
        api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _limits(monkeypatch, anonymous="2/minute")
    assert api_client.get("/api/v1/me").status_code == 401
    assert api_client.get("/api/v1/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    _assert_limited(api_client.get("/api/v1/me", headers={"X-Forwarded-For": "203.0.113.9"}))


def test_x_forwarded_for_is_ignored_by_default() -> None:
    spoofed = _request("GET", "/me", peer="10.0.0.5", headers={"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(spoofed) == "10.0.0.5"


def test_x_forwarded_for_is_read_behind_a_trusted_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_PROXIES", "10.0.0.1, 10.0.0.2")
    via_proxy = _request("GET", "/me", peer="10.0.0.1",
                         headers={"X-Forwarded-For": "6.6.6.6, 198.51.100.7, 10.0.0.2"})
    assert client_ip(via_proxy) == "198.51.100.7"     # the client's own entry can be forged
    direct = _request("GET", "/me", peer="10.0.0.9", headers={"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(direct) == "10.0.0.9"


def test_robot_callbacks_count_per_run_and_token(api_client: TestClient,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    _limits(monkeypatch, robot_callback="1/minute")
    url = "/api/v1/rpa/runs/2147483647/result"
    mine = {"Authorization": "Bearer robot-token"}
    assert api_client.post(url, json={"status": "done"}, headers=mine).status_code == 401
    _assert_limited(api_client.post("/rpa/runs/2147483647/result", json={"status": "done"},
                                    headers=mine))
    other = {"Authorization": "Bearer someone-else"}
    assert api_client.post(url, json={"status": "done"}, headers=other).status_code == 401


def test_the_tab_beacon_is_limited_by_address(api_client: TestClient,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    _limits(monkeypatch, anonymous="1/minute")
    url = "/api/v1/robot-runs/2147483647/abandon"
    body = {"content": b'{"token": "nope"}', "headers": {"Content-Type": "text/plain"}}
    assert api_client.post(url, **body).status_code in (403, 404)
    _assert_limited(api_client.post(url, **body))


def test_limits_can_be_switched_off(api_client: TestClient, grant,  # noqa: ANN001
                                    monkeypatch: pytest.MonkeyPatch) -> None:
    grant(ALICE, "viewer")
    _limits(monkeypatch, read="1/minute", enabled="off")
    for _ in range(3):
        assert api_client.get("/api/v1/me", headers=auth(ALICE)).status_code == 200


@pytest.mark.parametrize(("method", "path", "kind"), [
    ("GET", "/api/v1/cases", "read"), ("GET", "/me", "read"),
    ("POST", "/api/v1/licenses/upload", "llm"), ("POST", "/licenses/upload", "llm"),
    ("POST", "/api/v1/admin/users", "admin_write"), ("DELETE", "/admin/users/1/roles/2",
                                                      "admin_write"),
    ("POST", "/api/v1/tasks/1/complete", "write"), ("PUT", "/admin-ish", "write"),
])
def test_category(method: str, path: str, kind: str) -> None:
    assert category(method, path) == kind


def test_every_operation_documents_the_429_with_retry_after() -> None:
    for path, item in app.openapi()["paths"].items():
        for method, op in item.items():
            r429 = op["responses"].get("429")
            assert r429 and "Retry-After" in r429.get("headers", {}), (method, path)


def test_the_web_app_may_read_retry_after() -> None:
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert "Retry-After" in cors.kwargs["expose_headers"]
