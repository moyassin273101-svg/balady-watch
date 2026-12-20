"""P2.3 live stream: the case event outbox and GET /cases/{id}/events/stream (SSE)."""
import json
import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.requests import Request

from api.deps import INVALID_TOKEN, TokenError, token_expiry, verified_claims
from app.models import Case, CaseEvent, User
from app.services import events
from app.services.access import load_principal
from app.services.stream import read_events
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .conftest import auth
from .steps import task_at
from .test_agent_read_api import case_of, decide
from .test_cases import ADMIN, OFFICER, VIEWER, api_world, org  # noqa: F401 - fixtures
from .test_robots import MANAGER, OPERATOR, robot_task, storage, world  # noqa: F401 - fixtures

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")


@pytest.fixture(autouse=True)
def fast_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    """An open case's stream ends at once (its lifetime is over), so tests never wait."""
    monkeypatch.setenv("SSE_MAX_SECONDS", "0")
    monkeypatch.setenv("SSE_POLL_SECONDS", "0.01")
    monkeypatch.setenv("SSE_LOOK_BACK_SECONDS", "0")   # exact resume; late commits have a test


def close(session: Session, case: Case) -> None:
    case.state = "closed"
    events.emit(session, T, case.id, "case")
    session.commit()


def read(api_client: TestClient, case_id: int, email: str = VIEWER,
         **headers: str) -> list[dict]:
    """The stream's events as dicts {id, event, data}; comments are {"comment": ...}."""
    with api_client.stream("GET", f"/cases/{case_id}/events/stream",
                           headers={**auth(email), **headers}) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-cache"
        body = "".join(r.iter_text())
    out = []
    for block in filter(None, body.split("\n\n")):
        if block.startswith(":"):
            out.append({"comment": block[1:].strip()})
            continue
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        out.append({"id": int(fields["id"]), "event": fields["event"],
                    "data": json.loads(fields["data"])})
    return out


# --- The outbox ------------------------------------------------------------------------


def test_emit_refuses_an_unknown_type(session: Session, api_world: dict) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        events.emit(session, T, case_of(session, "RYD-001").id, "payment")


def test_opening_a_case_queues_its_first_event(session: Session,
                                               api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    [event] = session.query(CaseEvent).filter_by(case_id=case.id).all()
    assert (event.type, event.tenant_id, event.payload_json) == ("case", T, {})


def test_an_event_cannot_show_another_case(session: Session, api_world: dict) -> None:  # noqa: F811
    """A payload naming a row of another case sends nothing: every lookup is tied to the
    stream's own case."""
    mine, other = case_of(session, "RYD-001"), case_of(session, "JED-014")
    [foreign] = decide(session, other)
    events.emit(session, T, mine.id, "agent_step", {"agent_step_id": foreign.id})
    events.emit(session, T, mine.id, "task", {"task_id": task_at(other, "check_requirements").id})
    events.emit(session, T, mine.id, "robot_run", {"run_id": 12345})
    session.commit()
    admin = load_principal(session, session.query(User).filter_by(email=ADMIN).one())
    batch = read_events(session, admin, mine.id)
    assert [e.type for e in batch.events] == ["case"]
    assert batch.last_id == session.query(CaseEvent).filter_by(case_id=mine.id).order_by(
        CaseEvent.id.desc()).first().id                    # skipped events are not re-read


def test_an_event_committed_late_is_still_sent_once(session: Session,
                                                    api_world: dict) -> None:  # noqa: F811
    """Ids are given at INSERT, rows appear at COMMIT: a lower id can show up after the
    reader passed it. It is sent while fresh, and not twice on the same connection."""
    case = case_of(session, "RYD-001")
    admin = load_principal(session, session.query(User).filter_by(email=ADMIN).one())
    [opened] = session.query(CaseEvent).filter_by(case_id=case.id).all()
    now = opened.at

    def add(event_id: int, at: datetime) -> None:
        session.add(CaseEvent(id=event_id, tenant_id=T, case_id=case.id, type="case",
                              payload_json={}, at=at))
        session.commit()

    add(opened.id + 100, now)                               # the faster writer commits first
    first = read_events(session, admin, case.id, now=now)
    assert [e.id for e in first.events] == [opened.id, opened.id + 100]
    add(opened.id + 50, now)                                # the slower one, lower id
    sent = [e.id for e in first.events]

    late = read_events(session, admin, case.id, first.last_id, now=now, sent=sent)
    assert [e.id for e in late.events] == [opened.id + 50]
    assert late.last_id == first.last_id                    # the cursor never moves back
    again = read_events(session, admin, case.id, late.last_id, now=now,
                        sent=[*sent, opened.id + 50])
    assert again.events == []
    # Old rows are not resent: a reconnect long after gets only what is new.
    much_later = now + timedelta(minutes=5)
    assert read_events(session, admin, case.id, first.last_id, now=much_later).events == []


def test_a_bad_stream_setting_falls_back_to_the_default(
        monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    from api.stream import _seconds
    for bad in ("fast", "-3", ""):
        monkeypatch.setenv("SSE_PING_SECONDS", bad)
        assert _seconds("SSE_PING_SECONDS", 15) == 15
    assert "SSE_PING_SECONDS" in caplog.text
    monkeypatch.setenv("SSE_PING_SECONDS", "2.5")
    assert _seconds("SSE_PING_SECONDS", 15) == 2.5
    monkeypatch.delenv("SSE_PING_SECONDS")
    assert _seconds("SSE_PING_SECONDS", 15) == 15


# --- The endpoint ------------------------------------------------------------------------


def test_stream_sends_the_history_in_the_rest_shapes_and_ends_when_the_case_closes(
        api_client: TestClient, session: Session, api_world: dict,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSE_MAX_SECONDS", "30")        # only the closed case ends the stream
    case = case_of(session, "RYD-001")
    [step] = decide(session, case, task_id=task_at(case, "check_requirements").id)
    events.emit(session, T, case.id, "task", {"task_id": task_at(case, "check_requirements").id})
    close(session, case)

    started = time.monotonic()
    got = read(api_client, case.id)

    assert time.monotonic() - started < 5
    assert [e["event"] for e in got] == ["case", "agent_step", "task", "case"]
    assert [e["id"] for e in got] == sorted(e["id"] for e in got)
    steps = api_client.get(f"/cases/{case.id}/agent-steps", headers=auth(VIEWER)).json()
    assert got[1]["data"] == steps[0] and steps[0]["id"] == step.id
    timeline = api_client.get(f"/cases/{case.id}", headers=auth(VIEWER)).json()["timeline"]
    assert got[2]["data"] == timeline[0]
    # Events are rendered when sent: both `case` events show the case as it is now.
    assert got[0]["data"] == got[3]["data"] == {"id": case.id, "state": "closed",
                                                "current_step": None}


def test_stream_resumes_after_last_event_id(api_client: TestClient, session: Session,
                                            api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    decide(session, case, 3)
    everything = read(api_client, case.id)
    assert [e["event"] for e in everything] == ["case", "agent_step", "agent_step",
                                                "agent_step"]
    seen = everything[1]["id"]
    rest = read(api_client, case.id, **{"Last-Event-ID": str(seen)})
    assert [e["id"] for e in rest] == [e["id"] for e in everything[2:]]
    assert read(api_client, case.id, **{"Last-Event-ID": str(everything[-1]["id"])}) == []
    for bad in ("abc", "-1"):
        r = api_client.get(f"/cases/{case.id}/events/stream",
                           headers={**auth(VIEWER), "Last-Event-ID": bad})
        assert r.status_code == 422


def test_stream_follows_the_branch_scope(api_client: TestClient, session: Session,
                                         api_world: dict) -> None:  # noqa: F811
    mine, other = case_of(session, "RYD-001"), case_of(session, "JED-014")
    decide(session, mine)
    decide(session, other)
    # Inside the scope: the officer of RYD-001 reads their case's stream.
    assert [e["event"] for e in read(api_client, mine.id, OFFICER)] == ["case", "agent_step"]
    # Outside it: a 404 with the same message as a case that does not exist, and no events.
    hidden = api_client.get(f"/cases/{other.id}/events/stream", headers=auth(OFFICER))
    missing = api_client.get("/cases/999999/events/stream", headers=auth(OFFICER))
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json() == {"detail": "هذه الحالة غير موجودة"}
    assert "event:" not in hidden.text
    # A user without cases:read is refused before the case is looked up.
    assert api_client.get(f"/cases/{mine.id}/events/stream",
                          headers=auth("stranger@deraah.test")).status_code == 403


def test_stream_takes_the_token_from_the_header_only(api_client: TestClient, session: Session,
                                                     api_world: dict) -> None:  # noqa: F811
    url = f"/cases/{case_of(session, 'RYD-001').id}/events/stream"
    assert api_client.get(url).status_code == 401
    token = auth(VIEWER)["Authorization"].removeprefix("Bearer ")
    for params in ({"token": token}, {"access_token": token}, {"authorization": token}):
        assert api_client.get(url, params=params).status_code == 401
    assert api_client.get(url, headers={"Authorization": "Bearer nope"}).status_code == 401


def test_stream_pings_while_nothing_happens(api_client: TestClient, session: Session,
                                            api_world: dict,  # noqa: F811
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSE_MAX_SECONDS", "0.3")
    monkeypatch.setenv("SSE_PING_SECONDS", "0.05")
    got = read(api_client, case_of(session, "RYD-001").id)
    assert got[0]["event"] == "case"
    assert {"comment": "ping"} in got[1:] and all("comment" in e for e in got[1:])


def test_stream_carries_a_robot_run_with_its_steps(api_client: TestClient, session: Session,
                                                   world: dict) -> None:  # noqa: F811
    """The mock robot runs server-side: its run, steps and the task change are streamed."""
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case)
    assert api_client.post(f"/tasks/{task.id}/robot-run",
                           headers=auth(OPERATOR)).status_code == 201

    got = read(api_client, case.id, MANAGER)

    kinds = [e["event"] for e in got]
    assert kinds[:2] == ["case", "robot_run"] and kinds[-2:] == ["robot_run", "task"]
    assert kinds.count("robot_step") >= 2
    [run] = api_client.get(f"/cases/{case.id}/robot-runs", headers=auth(MANAGER)).json()
    last_run = [e["data"] for e in got if e["event"] == "robot_run"][-1]
    assert last_run == {k: v for k, v in run.items() if k != "steps"}
    assert last_run["status"] == "done"
    step = next(e["data"] for e in got if e["event"] == "robot_step")
    assert step["run_id"] == run["id"] and step["step"]["seq"] == run["steps"][0]["seq"]
    shots = [e["data"]["step"]["screenshot_url"] for e in got if e["event"] == "robot_step"]
    assert any(s and s.startswith("memory://") for s in shots)
    changed = got[-1]["data"]
    assert (changed["id"], changed["state"]) == (task.id, "checking")
    # `can_run_robot` is the reader's own: the manager is not the account's robot operator.
    assert changed["robot"]["key"] and changed["can_run_robot"] is False
    as_operator = read(api_client, case.id, OPERATOR)[-1]["data"]
    assert as_operator["can_run_robot"] is True


# --- The stream never outlives the access token -------------------------------------------


class _Verifier:
    """Verifies only the token "good" (with an exp); anything else is refused."""

    def __init__(self, exp: datetime) -> None:
        self.exp = exp

    def verify(self, token: str) -> dict[str, object]:
        if token != "good":
            raise TokenError(INVALID_TOKEN)
        return {"sub": "x", "exp": int(self.exp.timestamp())}


def _creds(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/me", "headers": [],
                    "client": ("10.0.0.5", 1234), "query_string": b""})


def test_token_expiry_is_the_exp_of_the_verified_token() -> None:
    at = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    claims = verified_claims(_req(), _creds("good"), _Verifier(at))
    assert token_expiry(claims) == datetime(2030, 1, 1, 12, 0)


def test_token_expiry_never_reads_an_unverified_token() -> None:
    """An unsigned token with an exp (what the old jwt.decode(verify_signature=False) read)
    is refused by the verifier before any expiry is taken from it."""
    at = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    unsigned = jwt.encode({"exp": int(at.timestamp())}, "k" * 32, algorithm="HS256")
    with pytest.raises(HTTPException) as refused:
        verified_claims(_req(), _creds(unsigned), _Verifier(at))
    assert refused.value.status_code == 401
    with pytest.raises(HTTPException):
        verified_claims(_req(), None, _Verifier(at))
    assert token_expiry(None) is None                      # no verified claims: no expiry
    assert token_expiry({"sub": "x"}) is None              # verified, but no exp
    assert token_expiry({"exp": "soon"}) is None


def test_the_stream_refuses_an_unverified_token(api_client: TestClient, session: Session,
                                               api_world: dict) -> None:  # noqa: F811
    at = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
    unsigned = jwt.encode({"exp": int(at.timestamp())}, "k" * 32, algorithm="HS256")
    r = api_client.get(f"/cases/{case_of(session, 'RYD-001').id}/events/stream",
                       headers={"Authorization": f"Bearer {unsigned}"})
    assert r.status_code == 401


def test_stream_closes_when_the_token_expires(api_client: TestClient, session: Session,
                                              api_world: dict,  # noqa: F811
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    import api.main as api_main
    monkeypatch.setenv("SSE_MAX_SECONDS", "30")
    soon = utc_now() + timedelta(seconds=0.2)
    api_main.app.dependency_overrides[token_expiry] = lambda: soon
    started = time.monotonic()
    got = read(api_client, case_of(session, "RYD-001").id)
    assert time.monotonic() - started < 5 and got[0]["event"] == "case"


def test_an_open_stream_holds_no_database_transaction(
        api_client: TestClient, session: Session, session_factory, api_world: dict,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The request's session is released before streaming: left open it would keep a
    transaction (and a pooled connection) for the stream's whole life and block writers."""
    import api.main as api_main
    from api.deps import get_db

    monkeypatch.setenv("SSE_MAX_SECONDS", "0.5")
    opened: list[Session] = []

    def _db():
        s = session_factory()
        opened.append(s)
        try:
            yield s
        finally:
            s.close()

    api_main.app.dependency_overrides[get_db] = _db
    url = f"/cases/{case_of(session, 'RYD-001').id}/events/stream"
    with api_client.stream("GET", url, headers=auth(VIEWER)) as r:
        assert r.status_code == 200
        assert opened and not any(s.in_transaction() for s in opened)
        r.read()
