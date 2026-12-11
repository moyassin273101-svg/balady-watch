"""API versioning (api/versioning.py, docs/API_CONTRACT_P2.md "Versioning").

Every route lives under /api/v1 and at its old path as a hidden alias with the same handler
and the same guards; only /api/v1 is published; aliases say they are deprecated, except the
robot callbacks, which stay unchanged. The authorization matrix and the route-guard test walk
both (tests/authz_routes.py), so 401/403 are checked on each path.
"""
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.versioning import API_V1, unversioned
from tests.authz_routes import endpoints, guards
from tests.conftest import auth

ENDPOINTS = endpoints(app)
V1 = {e.key: e for e in ENDPOINTS if e.path.startswith(API_V1 + "/")}
ALIASES = {e.key: e for e in ENDPOINTS if not e.path.startswith(API_V1 + "/")}


def test_every_route_has_a_v1_path_and_an_alias() -> None:
    assert len(V1) >= 41
    assert set(V1) == set(ALIASES)


@pytest.mark.parametrize("key", sorted(V1), ids=lambda k: f"{k[0]} {k[1]}")
def test_the_alias_runs_the_same_handler_with_the_same_guards(key: tuple[str, str]) -> None:
    v1, alias = V1[key].route, ALIASES[key].route
    assert v1.endpoint is alias.endpoint
    assert guards(v1) == guards(alias)


def test_the_published_contract_lists_v1_paths_only() -> None:
    paths = app.openapi()["paths"]
    assert paths and all(p.startswith(API_V1 + "/") for p in paths)
    assert {unversioned(p) for p in paths} == {k[1] for k in V1}


def test_operation_ids_and_schema_names_do_not_carry_the_version() -> None:
    """web/'s generated types key on them: only the paths say /api/v1."""
    spec = app.openapi()
    ids = [op["operationId"] for item in spec["paths"].values() for op in item.values()]
    assert len(ids) == len(set(ids)) >= 41
    assert "get_cases_cases_get" in ids
    assert not [i for i in ids if "api_v1" in i]
    assert not [n for n in spec["components"]["schemas"] if "api_v1" in n]


@pytest.mark.parametrize("path", ["/me", "/cases"])
def test_both_paths_refuse_without_a_token(api_client: TestClient, path: str) -> None:
    for url in (path, API_V1 + path):
        r = api_client.get(url)
        assert r.status_code == 401, (url, r.text)
        assert "detail" in r.json()


def test_an_alias_says_it_is_deprecated_and_names_its_successor(
        api_client: TestClient, grant) -> None:  # noqa: ANN001
    grant("viewer@deraah.test", "viewer")
    r = api_client.get("/regions", headers=auth("viewer@deraah.test"))
    assert r.status_code == 200
    assert r.headers["deprecation"] == "true"
    assert r.headers["link"] == '</api/v1/regions>; rel="successor-version"'
    r = api_client.get("/cases/2147483647", headers=auth("viewer@deraah.test"))
    assert r.headers["link"] == '</api/v1/cases/2147483647>; rel="successor-version"'


def test_a_refused_alias_call_is_marked_deprecated_too(api_client: TestClient) -> None:
    r = api_client.get("/me")
    assert r.status_code == 401 and r.headers["deprecation"] == "true"


def test_a_v1_response_is_not_deprecated(api_client: TestClient, grant) -> None:  # noqa: ANN001
    grant("viewer@deraah.test", "viewer")
    r = api_client.get(API_V1 + "/regions", headers=auth("viewer@deraah.test"))
    assert r.status_code == 200
    assert "deprecation" not in r.headers and "link" not in r.headers


def test_the_robot_callbacks_keep_their_old_path_unchanged(api_client: TestClient) -> None:
    for url in ("/rpa/runs/2147483647/result", API_V1 + "/rpa/runs/2147483647/result"):
        r = api_client.post(url, json={"status": "done"})
        assert r.status_code == 401, (url, r.text)
        assert "deprecation" not in r.headers


def test_an_unknown_path_is_not_called_deprecated(api_client: TestClient) -> None:
    r = api_client.get("/no-such-route")
    assert r.status_code == 404 and "deprecation" not in r.headers


def test_the_web_app_may_read_the_deprecation_headers() -> None:
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert {"Deprecation", "Link"} <= set(cors.kwargs["expose_headers"])
