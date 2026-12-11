"""Every error status the API returns is in openapi.json, with the body shape it documents.

Security weekly #1 (schemathesis ST103): 401/403 on every protected endpoint and
400/404/409/413/415/502 on some were not documented. api/errors.py documents them; these
tests send real requests that produce each status and check the contract lists it.
"""
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.errors import ROUTE_ERRORS, ErrorOut, ValidationErrors, api_routes, route_statuses
from api.main import app
from api.openapi_export import DEFAULT_PATH
from api.versioning import API_V1
from app.services import demo
from app.services.demo import demo_seed
from tests.conftest import auth

MANAGER = "licensing.manager@deraah.test"
SCHEMA = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _responses(method: str, template: str) -> dict[str, Any]:
    return SCHEMA["paths"][API_V1 + template][method.lower()]["responses"]


def test_every_name_in_route_errors_is_a_route() -> None:
    names = {route.name for _, route in api_routes(app.routes)}
    assert set(ROUTE_ERRORS) <= names, set(ROUTE_ERRORS) - names


def test_every_protected_route_documents_401_and_403() -> None:
    protected = 0
    for path, route in api_routes(app.routes):
        statuses = route_statuses(route)
        for method in route.methods:
            documented = SCHEMA["paths"][path][method.lower()]["responses"]
            assert {str(s) for s in statuses} <= set(documented), (method, path)
            if 401 in statuses and not path.startswith(API_V1 + "/rpa/"):
                assert "403" in documented, (method, path)
                protected += 1
    assert protected >= 35


def test_every_422_documents_both_shapes() -> None:
    either = {"anyOf": [{"$ref": "#/components/schemas/ValidationErrors"},
                        {"$ref": "#/components/schemas/ErrorOut"}]}
    seen = 0
    for path, ops in SCHEMA["paths"].items():
        for method, op in ops.items():
            if "422" in op["responses"]:
                assert op["responses"]["422"]["content"]["application/json"]["schema"] \
                    == either, (method, path)
                seen += 1
    assert seen > 25
    assert "HTTPValidationError" not in json.dumps(SCHEMA)


def _case(path: str, ids: dict[str, int]) -> str:
    return path.format(case=ids["RYD-001"])


# (method, path sent, documented template, user, request kwargs, expected status)
REQUESTS: list[tuple[str, str, str, str | None, dict[str, Any], int]] = [
    ("GET", "/cases", "/cases", None, {}, 401),
    ("GET", "/me", "/me", None, {"headers": {"Authorization": "Basic eDp5"}}, 401),
    ("GET", "/admin/users", "/admin/users", MANAGER, {}, 403),
    ("GET", "/admin/audit-log", "/admin/audit-log", MANAGER, {}, 403),
    ("GET", "/cases/2147483647", "/cases/{case_id}", demo.DEMO_ADMIN, {}, 404),
    ("GET", "/cases/0", "/cases/{case_id}", demo.DEMO_ADMIN, {}, 422),
    ("GET", "/assets?kind=nope", "/assets", demo.DEMO_ADMIN, {}, 422),
    ("POST", "/admin/users", "/admin/users", demo.DEMO_ADMIN,
     {"json": {"email": MANAGER}}, 409),
    ("POST", "/admin/users", "/admin/users", demo.DEMO_ADMIN,
     {"content": b"\xff\xfe\x00", "headers": {"Content-Type": "application/json"}}, 400),
    ("POST", "/admin/users", "/admin/users", demo.DEMO_ADMIN,
     {"content": b"{not json", "headers": {"Content-Type": "application/json"}}, 422),
    ("DELETE", "/admin/users/2147483647/roles/1", "/admin/users/{user_id}/roles/{grant_id}",
     demo.DEMO_ADMIN, {}, 404),
    ("POST", "/documents", "/documents", demo.DEMO_ADMIN,
     {"data": {"case_id": "{case}"}, "files": {"file": ("x.exe", b"MZ\x90\x00")}}, 415),
    ("POST", "/documents", "/documents", demo.DEMO_ADMIN,
     {"data": {"case_id": "2147483647"}, "files": {"file": ("x.pdf", PDF)}}, 404),
    ("POST", "/robot-runs/1/abandon", "/robot-runs/{run_id}/abandon", None,
     {"content": b"x" * 4096, "headers": {"Content-Type": "application/json"}}, 413),
    ("POST", "/rpa/runs/1/result", "/rpa/runs/{run_id}/result", None,
     {"json": {"status": "done"}, "headers": {"Authorization": "Bearer nope"}}, 401),
    ("POST", "/licenses/upload", "/licenses/upload", demo.DEMO_ADMIN,
     {"data": {"branch_code": "NOPE"}, "files": {"file": ("x.pdf", PDF)}}, 404),
    ("PUT", "/admin/portal-accounts/nope", "/admin/portal-accounts/{key}", demo.DEMO_ADMIN,
     {"json": {"nafath_owner_user_id": 1, "robot_operator_user_id": 1}}, 404),
]


@pytest.fixture
def demo_ids(session: Session, memory_storage: object) -> dict[str, int]:
    """The demo, with its documents in memory (no S3)."""
    return demo_seed(session)


@pytest.mark.parametrize(("method", "path", "template", "user", "kwargs", "status"), REQUESTS,
                         ids=[f"{r[5]}-{r[0]}-{r[1][:40]}" for r in REQUESTS])
def test_each_error_is_documented_with_its_shape(api_client: TestClient,
                                                 demo_ids: dict[str, int], method: str,
                                                 path: str, template: str, user: str | None,
                                                 kwargs: dict[str, Any], status: int) -> None:
    kwargs = dict(kwargs)                            # the parameter list is shared
    if "data" in kwargs:
        kwargs["data"] = {k: _case(v, demo_ids) for k, v in kwargs["data"].items()}
    headers = {**(auth(user) if user else {}), **kwargs.pop("headers", {})}
    r = api_client.request(method, _case(path, demo_ids), headers=headers, **kwargs)
    assert r.status_code == status, r.text
    assert str(status) in _responses(method, template), (method, template, status)
    body = r.json()
    if status == 422 and isinstance(body["detail"], list):
        ValidationErrors.model_validate(body)
    else:
        ErrorOut.model_validate(body)
