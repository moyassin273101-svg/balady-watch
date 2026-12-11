"""Every datetime the API sends carries its offset (RFC 3339), as `format: date-time` promises.

Security weekly #1 (schemathesis ST108): the columns hold naive UTC and the API sent
"2026-12-08T23:54:45.231456". The management demo fills every table the endpoints read.
"""
import json
import re
import typing
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.orm import Session

import api.schemas
import api.schemas_live
import api.schemas_registry
import api.schemas_robots
import api.schemas_tasks
from api.schemas_common import UtcDateTime
from app.services import demo
from app.services.demo import demo_seed
from tests.conftest import auth

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
AWARE = re.compile(r"(Z|[+-]\d{2}:\d{2})$")
MANAGER = "licensing.manager@deraah.test"


def _datetimes(value: Any) -> Iterator[str]:
    """Every string in a JSON value that looks like a datetime."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _datetimes(item)
    elif isinstance(value, list):
        for item in value:
            yield from _datetimes(item)
    elif isinstance(value, str) and ISO.match(value):
        yield value


@pytest.fixture
def demo_ids(session: Session, memory_storage: object) -> dict[str, int]:
    """The demo, with its documents in memory (no S3)."""
    return demo_seed(session)


def _paths(ids: dict[str, int]) -> list[tuple[str, str, str]]:
    """(method, path, user) of every endpoint that returns datetimes."""
    case = ids["RYD-001"]
    return [("GET", "/admin/audit-log", demo.DEMO_ADMIN),
            ("GET", "/admin/users", demo.DEMO_ADMIN),
            ("GET", "/admin/robot-definitions", demo.DEMO_ADMIN),
            ("GET", "/cases", demo.DEMO_ADMIN),
            *[("GET", f"/cases/{i}", demo.DEMO_ADMIN) for i in ids.values()],
            *[("GET", f"/cases/{i}/agent-steps", demo.DEMO_ADMIN) for i in ids.values()],
            *[("GET", f"/cases/{i}/robot-runs", demo.DEMO_ADMIN) for i in ids.values()],
            ("GET", "/dashboard/summary", demo.DEMO_ADMIN),
            ("GET", "/renewal-jobs", demo.DEMO_ADMIN),
            ("GET", "/robots/diagnostics", MANAGER),
            ("GET", "/me/tasks", MANAGER),
            ("GET", f"/cases/{case}", MANAGER),
            ("POST", "/check", demo.DEMO_ADMIN)]


def test_every_datetime_in_the_responses_has_an_offset(api_client: TestClient,
                                                       demo_ids: dict[str, int]) -> None:
    seen = 0
    for method, path, user in _paths(demo_ids):
        r = api_client.request(method, path, headers=auth(user))
        assert r.status_code == 200, (path, r.text)
        values = list(_datetimes(r.json()))
        assert all(AWARE.search(v) for v in values), (path, values)
        seen += len(values)
    assert seen > 50                    # the demo really filled the endpoints


def test_the_live_stream_sends_datetimes_with_an_offset(api_client: TestClient,
                                                        demo_ids: dict[str, int],
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSE_MAX_SECONDS", "0.3")
    monkeypatch.setenv("SSE_POLL_SECONDS", "0.1")
    case = demo_ids["RYD-001"]
    with api_client.stream("GET", f"/cases/{case}/events/stream",
                           headers=auth(demo.DEMO_ADMIN)) as r:
        lines = [line for line in r.iter_lines() if line.startswith("data:")]
    values = [v for line in lines for v in _datetimes(json.loads(line[5:]))]
    assert values and all(AWARE.search(v) for v in values), values


def test_every_stream_message_matches_the_wire_schema(api_client: TestClient,
                                                      demo_ids: dict[str, int],
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """openapi.json describes each SSE message as sent (schemathesis ST108): `id` digits,
    `event` one of the variants, `data` a JSON string of that variant's model."""
    from api.main import app
    from api.stream import EVENT_MODELS
    monkeypatch.setenv("SSE_MAX_SECONDS", "0.3")
    monkeypatch.setenv("SSE_POLL_SECONDS", "0.1")
    schema = app.openapi()["paths"]["/api/v1/cases/{case_id}/events/stream"]["get"]
    variants = {v["properties"]["event"]["const"]: v["properties"]
                for v in schema["responses"]["200"]["content"]["text/event-stream"]["schema"]
                ["oneOf"]}
    assert set(variants) == set(EVENT_MODELS)
    with api_client.stream("GET", f"/api/v1/cases/{demo_ids['RYD-001']}/events/stream",
                           headers=auth(demo.DEMO_ADMIN)) as r:
        text = "".join(r.iter_text())
    messages = [dict(line.split(": ", 1) for line in block.splitlines())
                for block in text.split("\n\n") if block.startswith("id: ")]
    assert len({m["event"] for m in messages}) >= 3, messages
    for message in messages:
        wire = variants[message["event"]]
        assert re.fullmatch(wire["id"]["pattern"].strip("^$"), message["id"])
        model = wire["data"]["contentSchema"]["$ref"].rsplit("/", 1)[-1]
        assert model == EVENT_MODELS[message["event"]].__name__
        EVENT_MODELS[message["event"]].model_validate_json(message["data"])


def _models() -> Iterator[type[BaseModel]]:
    for module in (api.schemas, api.schemas_live, api.schemas_registry, api.schemas_robots,
                   api.schemas_tasks):
        for value in vars(module).values():
            if isinstance(value, type) and issubclass(value, BaseModel) \
                    and value.__module__ == module.__name__:
                yield value


def test_no_response_schema_uses_a_bare_datetime() -> None:
    """A new field typed `datetime` would send a naive time: use UtcDateTime."""
    bare = []
    for model in _models():
        for name, field in model.model_fields.items():
            annotation = field.annotation
            types = typing.get_args(annotation) or (annotation,)
            if datetime in types and not any(
                    m in field.metadata for m in typing.get_args(UtcDateTime)[1:]):
                bare.append(f"{model.__name__}.{name}")
    assert bare == []
