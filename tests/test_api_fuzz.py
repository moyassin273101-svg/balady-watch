"""Property-based API tests from openapi.json (Schemathesis 4, in-process ASGI, no network).

The app runs in-process on an in-memory SQLite with two seeded tenants (fake demo data);
Keycloak is the FakeVerifier of conftest. Callers: admin, licensing_manager, a regional
manager scoped to one region, and a batch robot client token (for /rpa/batch).

Checks (docs/SECURITY.md "Property-based API tests"):
- every generated request: no 5xx, the response matches the schema (status, content type,
  body), and an error body carries no stack trace or internal path;
- every non-public operation without a token: 401;
- tenant B's ids asked by tenant A: 404.

`pytest -m slow tests/test_api_fuzz.py` runs every role with more examples; plain `pytest`
runs the quick subset (admin, fixed seed, few examples). Rate limits are off here (they have
their own tests): a fuzz run is many requests from one user by design.
"""
import faulthandler
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest
import schemathesis
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings
from schemathesis.checks import (
    content_type_conformance,
    response_schema_conformance,
    status_code_conformance,
)
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import api.main as api_main
from api.deps import get_db, get_verifier
from app.models import BATCH_ACTIONS, Asset, Base, Branch, Case, Task, Tenant, UserRole
from app.services import audit, robot_clients
from app.services.seed import seed_demo
from app.services.users import create_user, ensure_roles, grant_role
from app.tenancy import DEFAULT_TENANT_ID as A

from .authz_routes import PUBLIC
from .conftest import FakeVerifier, auth

B = "fuzz-other"
SEED_DAY = date(2026, 12, 15)       # the seeded data does not depend on the day of the run
ROLES = {"admin": "admin@fuzz.test", "licensing_manager": "manager@fuzz.test",
         "regional_manager": "regional@fuzz.test"}
QUICK = settings(max_examples=3, deadline=None, derandomize=True, database=None,
                 suppress_health_check=list(HealthCheck))
FULL = settings(max_examples=25, deadline=None, database=None,
                suppress_health_check=list(HealthCheck))
CHECKS = [status_code_conformance, content_type_conformance, response_schema_conformance]
# What must never reach a client: a Python trace, a file path of the server, SQL. A Windows
# path counts only with a .py file: a 422 echoes the caller's own input (FastAPI's `input`),
# and a fuzzer's "A:\\" there is not a leak (false positive found by the full run).
LEAK = re.compile(r"Traceback \(most recent call last\)|File \"[^\"]+\.py\"|"
                  r"[A-Za-z]:\\\\\S*\.py|/(?:home|usr|app|opt)/\S+\.py|sqlalchemy\.|"
                  r"\bSELECT\b .+ \bFROM\b|psycopg|sqlite3\.")

# The committed contract (the one the web consumes), not the app's /openapi.json route: the
# requests go through a TestClient without the app's lifespan (no global engine is opened).
OPENAPI = Path(__file__).resolve().parents[1] / "openapi.json"
# The live event stream (SSE) never ends by design: a TestClient would read it forever. Its
# guard (401 without a token, 404 for another tenant's case) is checked by the two
# deterministic tests below, which never open the stream. Not a finding. The robot console's
# stream (/rpa/console/stream) is the same kind: its guard is in the route x role matrix and
# tests/test_robot_console.py.
STREAMS = r"/(?:events|console)/stream$"
schema = schemathesis.openapi.from_path(str(OPENAPI)).exclude(path_regex=STREAMS)
TEST_SECONDS = 60       # one generated test (every example of one operation)


@dataclass
class World:
    robot_token: str
    other: dict[str, int]          # path parameter -> an id of tenant B


def _grant(session: Session, email: str, role: str, scope: tuple[str, str | None]) -> None:
    ensure_roles(session, A)
    user = create_user(session, A, email, None, audit.CLI)
    grant_role(session, A, user.id, role, scope[0], scope[1], audit.CLI)


def _first(session: Session, model: type, **where: object) -> int:
    q = select(model.id).where(model.tenant_id == B)
    for k, v in where.items():
        q = q.where(getattr(model, k) == v)
    return int(session.scalars(q.order_by(model.id)).first())


def _seed(session: Session, today: date | None = None) -> World:
    session.add_all([Tenant(id=A, name="Fuzz A"), Tenant(id=B, name="Fuzz B")])
    session.commit()
    seed_demo(session, tenant_id=A, today=today)
    seed_demo(session, tenant_id=B, today=today)
    _grant(session, ROLES["admin"], "admin", ("global", None))
    _grant(session, ROLES["licensing_manager"], "licensing_manager", ("global", None))
    _grant(session, ROLES["regional_manager"], "regional_manager", ("region", "central"))
    issued = robot_clients.create(session, A, audit.CLI, key="fuzz_robot",
                                  display_name_ar="روبوت الفحص",
                                  actions=sorted(BATCH_ACTIONS))
    ensure_roles(session, B)
    other_user = create_user(session, B, "someone@other.test", None, audit.CLI)
    grant = grant_role(session, B, other_user.id, "admin", "global", None, audit.CLI)
    session.commit()
    other = {"case_id": _first(session, Case), "task_id": _first(session, Task),
             "asset_id": _first(session, Asset), "branch_id": _first(session, Branch),
             "user_id": int(other_user.id), "grant_id": int(grant.id)}
    assert session.get(UserRole, grant.id) is not None
    return World(issued.token, other)


@pytest.fixture(scope="module")
def world() -> Iterator[World]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory() as s:
        made = _seed(s, today=SEED_DAY)

    def _db() -> Iterator[Session]:
        s = factory()
        try:
            yield s
        finally:
            s.close()
    api_main.app.dependency_overrides[get_db] = _db
    api_main.app.dependency_overrides[get_verifier] = FakeVerifier
    yield made
    api_main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture(autouse=True)
def hang_guard() -> Iterator[None]:
    """A hung request (a stream, a wait on something external, a loop) stops the run with
    every thread's traceback instead of hanging CI: stdlib faulthandler, no new dependency."""
    faulthandler.dump_traceback_later(TEST_SECONDS, exit=True)
    yield
    faulthandler.cancel_dump_traceback_later()


@pytest.fixture(autouse=True)
def fuzz_env(monkeypatch: pytest.MonkeyPatch, memory_storage: object) -> None:
    """The test setup of every other API test: files in memory, the offline extractor, no
    rate limits (they have their own tests; a fuzz run is many requests by design)."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "off")


def no_server_error(ctx: object, response: object, case: object) -> bool:
    """5xx is a failure (Schemathesis' own check re-sends the request over the network)."""
    status = int(getattr(response, "status_code", 0))
    if status >= 500:
        raise AssertionError(f"server error {status}: {getattr(response, 'text', '')[:300]}")
    return True


def server_text(body: str) -> str:
    """The answer without what the caller sent: a 422's `detail[*].input` echoes the request
    (a fuzzer's "sqlalchemy." there is not a leak); everything the server wrote stays."""
    try:
        data = json.loads(body)
    except ValueError:
        return body
    if isinstance(data, dict) and isinstance(data.get("detail"), list):
        data["detail"] = [{k: v for k, v in d.items() if k != "input"}
                          if isinstance(d, dict) else d for d in data["detail"]]
    return json.dumps(data, ensure_ascii=False)


def no_leak(ctx: object, response: object, case: object) -> bool:
    """A custom check: no stack trace, server path or SQL in any answer."""
    raw = getattr(response, "content", b"") or b""
    kind = str(getattr(response, "headers", {}).get("content-type", [""])).lower()
    if not any(t in kind for t in ("json", "text", "html")):
        return True                         # a file (xlsx, pdf): not an error body
    match = LEAK.search(server_text(raw.decode("utf-8", errors="replace")))
    if match:
        raise AssertionError(f"internal detail in the answer: {match.group(0)[:80]!r}")
    return True


_CLIENT: list[TestClient] = []


def _client() -> TestClient:
    """One client for the whole run (a client per request exhausts Windows sockets)."""
    if not _CLIENT:
        _CLIENT.append(TestClient(api_main.app))
    return _CLIENT[0]


def _headers(case: schemathesis.Case, world: World, email: str) -> dict[str, str]:
    if case.path.startswith("/api/v1/rpa/batch/"):
        return {"Authorization": f"Bearer {world.robot_token}"}
    return auth(email)


def _run(case: schemathesis.Case, world: World, email: str) -> None:
    headers = _headers(case, world, email)
    kwargs = case.as_transport_kwargs(base_url="http://testserver", headers=headers)
    cookies = kwargs.pop("cookies", None)
    if isinstance(kwargs.get("data"), (bytes, str)):
        kwargs["content"] = kwargs.pop("data")
    elif isinstance(kwargs.get("data"), dict):      # multipart form fields: text on the wire
        kwargs["data"] = {k: v if isinstance(v, (str, bytes)) else str(v)
                          for k, v in kwargs["data"].items()}
    if isinstance(kwargs.get("files"), list):        # (name, (filename, content, type)) parts
        kwargs["files"] = [(n, (f[0], f[1] if isinstance(f[1], (bytes, str)) else str(f[1]),
                                *f[2:])) if isinstance(f, tuple) else (n, str(f).encode())
                           for n, f in kwargs["files"]]
    client = _client()
    client.cookies.clear()
    if cookies:
        client.cookies.update(cookies)
    response = client.request(**kwargs)
    response.request.read()                 # a multipart body is streamed; validation reads it
    case.validate_response(response, checks=CHECKS, additional_checks=[no_server_error, no_leak],
                           headers=headers, transport_kwargs=kwargs)


@schema.parametrize()
@QUICK
def test_quick_admin(case: schemathesis.Case, world: World) -> None:
    _run(case, world, ROLES["admin"])


@pytest.mark.slow
@pytest.mark.parametrize("role", sorted(ROLES))
@schema.parametrize()
@FULL
def test_full_every_role(case: schemathesis.Case, world: World, role: str) -> None:
    _run(case, world, ROLES[role])


# --- deterministic checks over every operation ------------------------------------------

def _operations() -> list[tuple[str, str]]:
    out = []
    for path, methods in schema.raw_schema["paths"].items():
        for method in methods:
            if method in ("get", "post", "put", "patch", "delete"):
                out.append((method.upper(), path))
    return sorted(out)


def _unversioned(path: str) -> str:
    return path.removeprefix("/api/v1")


def _fill(path: str, values: dict[str, int | str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), "x_1")), path)


@pytest.mark.parametrize(("method", "path"), _operations())
def test_no_token_is_401(world: World, method: str, path: str) -> None:
    if (method, _unversioned(path)) in PUBLIC:
        pytest.skip(f"public: {PUBLIC[(method, _unversioned(path))]}")
    r = TestClient(api_main.app).request(method, _fill(path, {k: 1 for k in world.other}))
    assert r.status_code == 401, (method, path, r.status_code, r.text[:200])
    assert not LEAK.search(r.text)


CROSS = [(m, p) for m, p in _operations()
         if m in ("GET", "DELETE") and re.search(r"\{(case|task|asset|branch|user|grant)_id\}", p)]


def _required_query(method: str, path: str) -> dict[str, str]:
    """A valid value for each required query parameter (so a 422 does not hide the 404)."""
    op = schema.raw_schema["paths"][path][method.lower()]
    out = {}
    for p in op.get("parameters", []):
        if p.get("in") == "query" and p.get("required"):
            s = p.get("schema", {})
            ref = s.get("$ref", "").rsplit("/", 1)[-1]
            s = schema.raw_schema["components"]["schemas"].get(ref, s) if ref else s
            out[p["name"]] = str((s.get("enum") or ["x"])[0])
    return out


@pytest.mark.parametrize(("method", "path"), CROSS)
def test_another_tenants_ids_are_404(world: World, method: str, path: str) -> None:
    """Tenant A's admin (every permission, every branch) asks for tenant B's rows."""
    url = _fill(path, world.other)
    r = TestClient(api_main.app).request(method, url, headers=auth(ROLES["admin"]),
                                         params=_required_query(method, path))
    assert r.status_code == 404, (method, url, r.status_code, r.text[:200])
    assert not LEAK.search(r.text)


def test_the_leak_check_ignores_echoed_input_only() -> None:
    echoed = json.dumps({"detail": [{"type": "x", "loc": ["query", "q"],
                                     "msg": "bad", "input": "sqlalchemy.exc"}]})
    assert not LEAK.search(server_text(echoed))
    written = json.dumps({"detail": [{"type": "x", "loc": ["query", "q"],
                                      "msg": "sqlalchemy.exc.OperationalError", "input": "1"}]})
    assert LEAK.search(server_text(written))
    assert LEAK.search(server_text('{"detail": "Traceback (most recent call last)"}'))
