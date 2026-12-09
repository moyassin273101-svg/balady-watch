"""Ids from the caller are Postgres `integer`: a larger one, zero or a negative one is a 422,
never a 500 (schemathesis ST101: "integer out of range")."""
import pytest
from fastapi.testclient import TestClient

from tests.conftest import auth

ADMIN = "admin@deraah.test"
BAD = ["9223372036854775808", "2147483648", "0", "-1"]
PATHS = [("GET", "/cases/{}"), ("GET", "/cases/{}/agent-steps"), ("GET", "/cases/{}/robot-runs"),
         ("GET", "/cases/{}/events/stream"), ("POST", "/tasks/{}/complete"),
         ("POST", "/tasks/{}/decide"), ("POST", "/tasks/{}/robot-run"),
         ("POST", "/robot-runs/{}/launch"), ("POST", "/robot-runs/{}/cancel"),
         ("POST", "/robot-runs/{}/heartbeat"), ("POST", "/robot-runs/{}/abandon"),
         ("POST", "/rpa/runs/{}/result"), ("POST", "/admin/users/{}/roles"),
         ("DELETE", "/admin/users/1/roles/{}"), ("DELETE", "/admin/users/{}/roles/1")]


@pytest.fixture
def admin(grant) -> dict[str, str]:  # noqa: ANN001 - conftest fixture
    grant(ADMIN, "admin")
    return auth(ADMIN)


@pytest.mark.parametrize("value", BAD)
@pytest.mark.parametrize(("method", "path"), PATHS)
def test_an_id_out_of_range_is_a_422(api_client: TestClient, admin: dict[str, str],
                                     method: str, path: str, value: str) -> None:
    r = api_client.request(method, path.format(value), headers=admin, json={})
    assert r.status_code == 422, (path, value, r.text)


@pytest.mark.parametrize(("name", "value"), [("offset", "9223372036854775808"),
                                             ("assignee_id", "0"),
                                             ("assignee_id", "2147483648")])
def test_query_numbers_out_of_range_are_a_422(api_client: TestClient, admin: dict[str, str],
                                              name: str, value: str) -> None:
    assert api_client.get(f"/cases?{name}={value}", headers=admin).status_code == 422


def test_a_document_for_a_case_id_out_of_range_is_a_422(api_client: TestClient,
                                                        admin: dict[str, str]) -> None:
    r = api_client.post("/documents", headers=admin, data={"case_id": "9223372036854775808"},
                        files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")})
    assert r.status_code == 422


def test_the_largest_id_is_still_valid_and_simply_not_found(api_client: TestClient,
                                                            admin: dict[str, str]) -> None:
    assert api_client.get("/cases/2147483647", headers=admin).status_code == 404


def test_a_last_event_id_out_of_range_is_a_422(api_client: TestClient,
                                               admin: dict[str, str]) -> None:
    r = api_client.get("/cases/1/events/stream",
                       headers={**admin, "Last-Event-ID": "9223372036854775808"})
    assert r.status_code == 422
