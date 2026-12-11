"""api/limits.py: bodies of the token-only endpoints are capped before they are parsed."""
from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from api.limits import ABANDON_CAP, CALLBACK_CAP, BodyCapMiddleware, body_cap


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(BodyCapMiddleware)

    @app.post("/{path:path}")
    async def echo(request: Request) -> dict:
        return {"size": len(await request.body())}

    return TestClient(app)


def test_caps_only_the_unauthenticated_paths() -> None:
    assert body_cap("/robot-runs/7/abandon") == ABANDON_CAP
    assert body_cap("/rpa/runs/7/steps") == body_cap("/rpa/runs/7/files") == CALLBACK_CAP
    assert body_cap("/rpa/runs/7/result") == CALLBACK_CAP
    assert body_cap("/licenses/upload") is None and body_cap("/robot-runs/7/launch") is None


def test_the_versioned_paths_have_the_same_caps() -> None:
    assert body_cap("/api/v1/robot-runs/7/abandon") == ABANDON_CAP
    assert body_cap("/api/v1/rpa/runs/7/files") == CALLBACK_CAP
    assert body_cap("/api/v1/licenses/upload") is None
    assert body_cap("/api/v2/rpa/runs/7/files") is None and body_cap("/x/rpa/runs/7/files") is None


def test_declared_length_over_the_cap_is_refused(client: TestClient) -> None:
    r = client.post("/robot-runs/7/abandon", content=b"x" * (ABANDON_CAP + 1))
    assert r.status_code == 413 and "حجم الطلب" in r.json()["detail"]
    assert client.post("/robot-runs/7/abandon", content=b"x" * 100).json() == {"size": 100}
    assert client.post("/elsewhere", content=b"x" * (ABANDON_CAP * 4)).status_code == 200


def test_a_chunked_body_is_counted_as_it_streams(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:      # no Content-Length: sent chunked
        for _ in range(4):
            yield b"x" * 512
    assert client.post("/robot-runs/7/abandon", content=chunks()).status_code == 413
