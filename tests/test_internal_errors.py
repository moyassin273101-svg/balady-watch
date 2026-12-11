"""Rule 9 (AGENTS.md "Security non-negotiables"): never expose a stack trace. An uncaught
exception is a 500 with a generic Arabic message and a request id; the trace goes to the log
only, redacted."""
import asyncio
import logging

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from api.deps import get_principal
from api.errors import ErrorOut
from api.failsafe import INTERNAL_ERROR, InternalErrorMiddleware, docs_urls, redact
from api.main import app
from app.services.access import Principal
from tests.conftest import auth

SECRET_URL = "postgresql://bw_app:hunter2-db-pass@10.0.0.5:5432/balady"
boom = APIRouter()


@boom.get("/__boom")
def _boom(principal: Principal = Depends(get_principal)) -> dict:
    raise RuntimeError(f"SELECT * FROM users WHERE x=1 -- {SECRET_URL} Bearer eyJhbGciOi.abc.def")


@pytest.fixture
def client(api_client: TestClient, grant) -> TestClient:  # noqa: ANN001
    grant("boom@matrix.test", "viewer")
    app.include_router(boom)
    yield TestClient(app, raise_server_exceptions=False)
    app.router.routes[:] = [r for r in app.router.routes
                            if getattr(r, "original_router", None) is not boom
                            and getattr(r, "path", None) != "/__boom"]


def test_an_uncaught_error_is_a_generic_arabic_500(client: TestClient,
                                                   caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR, logger="balady_watch.api.errors"):
        r = client.get("/__boom", headers=auth("boom@matrix.test"))
    assert r.status_code == 500
    body = ErrorOut.model_validate(r.json())
    assert body.detail == INTERNAL_ERROR and body.request_id
    assert r.headers["X-Request-ID"] == body.request_id
    for leak in ("Traceback", "RuntimeError", "SELECT", ".py", "hunter2", "eyJhbGciOi",
                 "line "):
        assert leak not in r.text, leak
    logged = caplog.text
    assert "Traceback" in logged and body.request_id in logged and "RuntimeError" in logged
    assert "hunter2" not in logged and "eyJhbGciOi" not in logged
    assert all(rec.exc_info is None for rec in caplog.records)


def test_a_well_formed_incoming_request_id_is_kept(client: TestClient) -> None:
    r = client.get("/__boom", headers={**auth("boom@matrix.test"),
                                       "X-Request-ID": "req-12345678"})
    assert r.json()["request_id"] == "req-12345678"
    r = client.get("/__boom", headers={**auth("boom@matrix.test"),
                                       "X-Request-ID": "<script>alert(1)</script>"})
    assert r.json()["request_id"] != "<script>alert(1)</script>"


def test_the_500_carries_cors_headers_for_the_web_app(client: TestClient) -> None:
    """InternalErrorMiddleware sits inside CORS, or the browser cannot read the 500."""
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    origin = cors.kwargs["allow_origins"][0]
    r = client.get("/__boom", headers={**auth("boom@matrix.test"), "Origin": origin})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == origin


def test_a_stream_that_already_started_is_not_answered_twice() -> None:
    sent: list[int] = []

    async def broken(scope, receive, send) -> None:  # noqa: ANN001
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("mid-stream")

    async def send(message) -> None:  # noqa: ANN001
        if message["type"] == "http.response.start":
            sent.append(message["status"])

    asyncio.run(InternalErrorMiddleware(broken)({"type": "http", "path": "/s"}, None, send))
    assert sent == [200]


def test_redact_removes_credentials_tokens_and_secret_values(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSy-very-secret")
    jwt = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl"
    text = redact(f"{SECRET_URL} Authorization: Bearer abc.def.ghi key=AIzaSy-very-secret "
                  f"token={jwt} (from a claim)")
    assert "hunter2" not in text and "abc.def.ghi" not in text and "AIzaSy" not in text
    assert "eyJ" not in text and "c2lnbmF0dXJl" not in text
    assert "postgresql://***:***@10.0.0.5" in text


def test_debug_is_off() -> None:
    assert app.debug is False


@pytest.mark.parametrize(("env", "docs", "expected"), [
    ("production", "", None), ("production", "on", "/docs"),
    ("development", "", "/docs"), ("test", "", "/docs"),
])
def test_docs_are_off_in_production_unless_asked(monkeypatch: pytest.MonkeyPatch, env: str,
                                                 docs: str, expected: str | None) -> None:
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("API_DOCS", docs)
    urls = docs_urls()
    assert urls["docs_url"] == expected
    assert (urls["openapi_url"] is None) == (expected is None)
