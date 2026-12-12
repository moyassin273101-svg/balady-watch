"""Structured logs and request ids (app/logging_setup.py, api/request_context.py).

Every request has an id (the caller's when well formed), returned in X-Request-ID and on
every log line of the request with the tenant and internal user id; one access line names
the route template, the status and the duration; no secret reaches the output.
"""
import io
import json
import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app import log_context
from app.logging_setup import configure_logging
from app.redaction import redact
from tests.conftest import auth

VIEWER = "viewer@deraah.test"


@pytest.fixture
def json_log(monkeypatch: pytest.MonkeyPatch) -> Iterator[io.StringIO]:
    """The platform's handler in JSON, writing to a buffer; removed afterwards."""
    monkeypatch.setenv("LOG_FORMAT", "json")
    out = io.StringIO()
    handler = configure_logging(out)
    yield out
    logging.getLogger().removeHandler(handler)


def lines(out: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]


def access_lines(out: io.StringIO) -> list[dict]:
    return [line for line in lines(out) if line["logger"] == "balady_watch.access"]


def test_the_access_line_has_the_request_fields(api_client: TestClient, grant,  # noqa: ANN001
                                                json_log: io.StringIO) -> None:
    user_id = grant(VIEWER, "viewer").user_id
    r = api_client.get("/api/v1/regions", headers=auth(VIEWER))
    assert r.status_code == 200
    rid = r.headers["X-Request-ID"]
    (line,) = access_lines(json_log)
    assert line["request_id"] == rid and line["route"] == "/api/v1/regions"
    assert line["status"] == 200 and line["method"] == "GET"
    assert line["tenant_id"] == "deraah" and line["user_id"] == user_id
    assert isinstance(line["duration_ms"], float)
    assert line["ts"].endswith("Z") and line["level"] == "INFO"
    assert VIEWER not in json_log.getvalue()                 # the internal id, never the email


def test_the_alias_route_is_logged_without_the_version(api_client: TestClient,
                                                       json_log: io.StringIO) -> None:
    api_client.get("/me")
    assert access_lines(json_log)[0]["route"] == "/me"


def test_a_well_formed_incoming_request_id_is_kept(api_client: TestClient,
                                                   json_log: io.StringIO) -> None:
    r = api_client.get("/api/v1/me", headers={"X-Request-ID": "web-1234abcd"})
    assert r.headers["X-Request-ID"] == "web-1234abcd"
    assert access_lines(json_log)[0]["request_id"] == "web-1234abcd"


@pytest.mark.parametrize("bad", ["short", "x" * 65, "has space 123", "a/b/c/d/e/f",
                                 "id\nforged-line"])
def test_a_malformed_request_id_is_replaced(api_client: TestClient, bad: str) -> None:
    r = api_client.get("/api/v1/me", headers={"X-Request-ID": bad.replace("\n", "%0A")})
    rid = r.headers["X-Request-ID"]
    assert rid != bad and log_context.valid_request_id(rid)


def test_a_refused_request_is_logged_with_its_status(api_client: TestClient,
                                                     json_log: io.StringIO) -> None:
    r = api_client.get("/api/v1/cases")
    (line,) = access_lines(json_log)
    assert line["status"] == 401 and line["request_id"] == r.headers["X-Request-ID"]
    assert "user_id" not in line


def test_the_500_and_its_log_lines_share_the_id(api_client: TestClient, grant,  # noqa: ANN001
                                                json_log: io.StringIO,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    import api.routes_core as routes_core
    grant(VIEWER, "viewer")

    class Broken:
        def __getattr__(self, name: str) -> object:
            raise RuntimeError("db down: postgresql://app:hunter22@db/x")

    monkeypatch.setattr(routes_core, "Region", Broken())    # the query fails inside the route
    r = api_client.get("/api/v1/regions", headers=auth(VIEWER))
    assert r.status_code == 500
    rid = r.json()["request_id"]
    assert r.headers["X-Request-ID"] == rid
    by_logger = {line["logger"]: line for line in lines(json_log)}
    assert by_logger["balady_watch.api.errors"]["request_id"] == rid
    assert by_logger["balady_watch.access"]["status"] == 500
    assert "hunter22" not in json_log.getvalue()


def test_robot_callbacks_log_their_run(api_client: TestClient, json_log: io.StringIO) -> None:
    api_client.post("/api/v1/rpa/runs/2147483647/result", json={"status": "done"},
                    headers={"Authorization": "Bearer robot-token-value"})
    line = access_lines(json_log)[0]
    assert line["run_id"] == "2147483647" and line["status"] == 401
    assert "robot-token-value" not in json_log.getvalue()


SECRETS = {
    "bearer": "Authorization: Bearer abcdefghijklmnop",
    "jwt": "token eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJlX3ZhbHVl",
    "cookie": "Cookie: KEYCLOAK_SESSION=s3cr3tsessionvalue",
    "presigned": "https://s3/x.pdf?X-Amz-Credential=AKIAEXAMPLE&X-Amz-Signature=deadbeefcafe",
    "password": "login failed password=Pa55word!x",
    "api_key": "gemini key AIzaSyA1234567890abcdefghijklmnopq",
    "anthropic": "key sk-ant-api03-abcdefghijklmnop",
    "url": "postgresql://bw:dbpassword123@127.0.0.1/balady",
    "json": '{"client_secret": "kc-client-secret-1"}',
}
LEAKS = ["abcdefghijklmnop", "c2lnbmF0dXJlX3ZhbHVl", "s3cr3tsessionvalue", "deadbeefcafe",
         "AKIAEXAMPLE", "Pa55word!x", "AIzaSyA1234567890", "dbpassword123",
         "kc-client-secret-1"]


@pytest.mark.parametrize("name", sorted(SECRETS))
def test_known_secret_patterns_never_reach_the_output(name: str, json_log: io.StringIO) -> None:
    logging.getLogger("balady_watch.test").warning("leak? %s", SECRETS[name])
    try:
        raise ValueError(SECRETS[name])
    except ValueError:
        logging.getLogger("balady_watch.test").exception("failed")
    out = json_log.getvalue()
    assert not [leak for leak in LEAKS if leak in out], out


def test_redact_keeps_ordinary_text() -> None:
    text = "case 12 moved to waiting_human (task 7, token_expiry ok)"
    assert redact(text) == text


def test_text_is_the_default_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    out = io.StringIO()
    handler = configure_logging(out)
    try:
        token = log_context.start(request_id="req-12345678", user_id=7)
        logging.getLogger("balady_watch.test").info("hello password=abc123456")
        log_context.end(token)
    finally:
        logging.getLogger().removeHandler(handler)
    line = out.getvalue().strip()
    assert "hello" in line and "request_id=req-12345678" in line and "user_id=7" in line
    assert "abc123456" not in line and not line.startswith("{")


def test_configuring_twice_keeps_one_handler() -> None:
    first, second = configure_logging(io.StringIO()), configure_logging(io.StringIO())
    try:
        root = logging.getLogger().handlers
        assert second in root and first not in root
    finally:
        logging.getLogger().removeHandler(second)
