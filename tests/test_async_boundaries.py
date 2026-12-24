"""Blocking work never runs on the event loop: an `async def` route does not take the DB
session, and no DB connection is held while the (slow) certificate extractor runs."""
import inspect
from collections.abc import Iterator

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from sqlalchemy import event
from sqlalchemy.engine import Engine

import api.main as api_main
from api.deps import get_db
from tests.conftest import auth
from tests.test_license_intake import OFFICER, PDF, extract, people, reads  # noqa: F401

# The SSE stream is async by need (it waits between polls). It releases the request's
# session before streaming and reads in the thread pool (api/stream.py).
ASYNC_WITH_DB_ALLOWED = {"stream_case_events"}


def _calls(dep: Dependant) -> Iterator[object]:
    for sub in dep.dependencies:
        yield sub.call
        yield from _calls(sub)


def test_no_async_route_takes_the_db_session() -> None:
    bad = [route.path for route in api_main.app.routes
           if isinstance(route, APIRoute) and inspect.iscoroutinefunction(route.endpoint)
           and route.endpoint.__name__ not in ASYNC_WITH_DB_ALLOWED
           and get_db in set(_calls(route.dependant))]
    assert bad == [], f"async def routes on the DB session (make them sync def): {bad}"


@pytest.fixture
def held(engine: Engine) -> Iterator[list[int]]:
    """How many connections are checked out right now (one counter, updated by events)."""
    out = [0]

    def checkout(*_: object) -> None:
        out[0] += 1

    def checkin(*_: object) -> None:
        out[0] -= 1
    event.listen(engine, "checkout", checkout)
    event.listen(engine, "checkin", checkin)
    yield out
    event.remove(engine, "checkout", checkout)
    event.remove(engine, "checkin", checkin)


@pytest.fixture
def slow_extractor(monkeypatch: pytest.MonkeyPatch, held: list[int],
                   reads: dict) -> list[int]:  # noqa: F811
    seen: list[int] = []
    answer = reads["answer"]

    def fake(file_path: str = "upload", data: bytes | None = None, mime: str = "") -> dict:
        seen.append(held[0])
        return dict(answer)
    monkeypatch.setattr("app.extractor.extract", fake)
    return seen


def test_no_connection_is_held_while_extract_reads(api_client, session, people,  # noqa: ANN001, F811
                                                   slow_extractor, memory_storage) -> None:  # noqa: ANN001
    session.close()
    r = extract(api_client)
    assert r.status_code == 201, r.text
    assert slow_extractor == [0]


def test_no_connection_is_held_while_the_old_upload_reads(api_client, session, people,  # noqa: ANN001, F811
                                                          slow_extractor) -> None:  # noqa: ANN001
    session.close()
    r = api_client.post("/api/v1/licenses/upload", data={"branch_code": "RYD-001"},
                        headers=auth(OFFICER), files={"file": ("c.pdf", PDF, "application/pdf")})
    assert r.status_code in (201, 409, 422), r.text
    assert slow_extractor == [0]


def test_a_branch_closed_while_extract_reads_gets_no_draft(
        api_client, session_factory, people, reads, monkeypatch, memory_storage) -> None:  # noqa: ANN001, F811
    from app.models import Branch, LicenseDraft
    answer = reads["answer"]

    def closes_the_branch(file_path: str = "upload", data: bytes | None = None,
                          mime: str = "") -> dict:
        with session_factory() as s:
            s.query(Branch).filter_by(code="RYD-001").update({"is_active": False})
            s.commit()
        return dict(answer)
    monkeypatch.setattr("app.extractor.extract", closes_the_branch)
    r = extract(api_client)
    assert r.status_code == 409, r.text
    with session_factory() as s:
        assert s.query(LicenseDraft).count() == 0
