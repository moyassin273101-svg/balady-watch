"""Robot clients (renewal v4 design §g): the tokens of the daily batch robots.

The token is shown once and stored as SHA-256; it reaches only /rpa/batch/{its actions} of
its own tenant; user sessions are refused on batch routes and robot tokens on user routes;
create, rotate, revoke and refusals are audited, and the token is never logged."""
import logging
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from api.ratelimit import settings
from app.models import AuditLog, RobotClient, Tenant
from app.services import audit
from app.services import robot_clients as svc
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .conftest import auth

ADMIN = "admin@deraah.test"
MANAGER = "licensing.manager@deraah.test"
OPEN, READ = "masar_open_request", "masar_read_reply"


@pytest.fixture
def admin(grant) -> str:  # noqa: ANN001
    grant(ADMIN, "admin")
    grant(MANAGER, "licensing_manager")
    return ADMIN


def _create(client: TestClient, key: str = "masar_daily", actions: tuple[str, ...] = (OPEN,),
            **body: object) -> object:
    return client.post("/admin/robot-clients", headers=auth(ADMIN),
                       json={"key": key, "display_name_ar": "روبوت مسار", "actions": actions,
                             **body})


def _check(client: TestClient, token: str | None, action: str = OPEN) -> object:
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    return client.get(f"/api/v1/rpa/batch/{action}/check", headers=headers)


@pytest.fixture
def token(api_client: TestClient, admin: str) -> str:
    r = _create(api_client)
    assert r.status_code == 201, r.text
    return r.json()["token"]


# --- Issuing --------------------------------------------------------------------------


def test_the_token_is_shown_once_and_only_its_hash_is_stored(api_client: TestClient,
                                                             session: Session,
                                                             admin: str) -> None:
    r = _create(api_client)
    body = r.json()
    assert r.status_code == 201 and r.headers["Cache-Control"] == "no-store"
    assert body["token"].startswith("bwr_") and len(body["token"]) > 40
    row = session.query(RobotClient).filter_by(key="masar_daily").one()
    assert row.token_hash == svc.token_hash(body["token"]) and body["token"] not in str(
        row.__dict__)
    assert row.tenant_id == T and row.actions == [OPEN]
    assert row.expires_at - utc_now() <= timedelta(days=365, seconds=5)
    listed = api_client.get("/admin/robot-clients", headers=auth(ADMIN)).json()
    assert [c["key"] for c in listed] == ["masar_daily"] and "token" not in listed[0]
    created = session.query(AuditLog).filter_by(action="robot_client.create").one()
    assert created.actor == ADMIN and body["token"] not in str(created.after)


@pytest.mark.parametrize("body, status", [
    ({"days": 366}, 422), ({"days": 0}, 422), ({"actions": []}, 422),
    ({"actions": ["submit_renewal"]}, 422), ({"key": "Bad Key"}, 422),
    ({"display_name_ar": ""}, 422), ({"extra": 1}, 422),
])
def test_bad_input_is_refused(api_client: TestClient, admin: str, body: dict,
                              status: int) -> None:
    payload = {"key": "masar_daily", "display_name_ar": "روبوت", "actions": [OPEN], **body}
    r = api_client.post("/admin/robot-clients", headers=auth(ADMIN), json=payload)
    assert r.status_code == status, r.text


def test_a_taken_key_is_409(api_client: TestClient, admin: str) -> None:
    assert _create(api_client).status_code == 201
    r = _create(api_client)
    assert r.status_code == 409 and r.json()["detail"] == "هذا المفتاح مستخدم لروبوت آخر"


def test_only_a_tenant_admin_manages_robot_clients(api_client: TestClient, admin: str) -> None:
    r = api_client.post("/admin/robot-clients", headers=auth(MANAGER),
                        json={"key": "x_robot", "display_name_ar": "x", "actions": [OPEN]})
    assert r.status_code == 403
    assert api_client.get("/admin/robot-clients", headers=auth(MANAGER)).status_code == 403
    assert api_client.post("/admin/robot-clients/x_robot/revoke",
                           headers=auth(MANAGER)).status_code == 403


# --- The batch guard ------------------------------------------------------------------


def test_a_valid_token_reaches_its_action(api_client: TestClient, session: Session,
                                          token: str) -> None:
    r = _check(api_client, token)
    assert r.status_code == 200, r.text
    assert r.json()["client_key"] == "masar_daily" and r.json()["action"] == OPEN
    assert session.query(RobotClient).one().last_used_at is not None


def test_no_token_is_401(api_client: TestClient, token: str) -> None:
    r = _check(api_client, None)
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"


def test_a_wrong_token_is_401(api_client: TestClient, token: str) -> None:
    assert _check(api_client, token[:-2] + "xx").status_code == 401
    assert _check(api_client, "bwr_" + "a" * 43).status_code == 401


def test_a_revoked_token_is_401_and_audited(api_client: TestClient, session: Session,
                                            token: str) -> None:
    r = api_client.post("/admin/robot-clients/masar_daily/revoke", headers=auth(ADMIN))
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert _check(api_client, token).status_code == 401
    refused = session.query(AuditLog).filter_by(action="robot_client.refused").one()
    assert refused.after == {"action": OPEN, "reason": "revoked"}
    assert refused.outcome == "denied" and refused.actor == "robot_client:masar_daily"
    again = api_client.post("/admin/robot-clients/masar_daily/revoke", headers=auth(ADMIN))
    assert again.status_code == 409


def test_an_expired_token_is_401(api_client: TestClient, session: Session,
                                 token: str) -> None:
    row = session.query(RobotClient).one()
    row.expires_at = utc_now() - timedelta(seconds=1)
    session.commit()
    assert _check(api_client, token).status_code == 401
    refused = session.query(AuditLog).filter_by(action="robot_client.refused").one()
    assert refused.after["reason"] == "expired"


def test_an_action_the_client_does_not_hold_is_403(api_client: TestClient, session: Session,
                                                   token: str) -> None:
    r = _check(api_client, token, READ)
    assert r.status_code == 403 and r.json()["detail"] == svc.NOT_ALLOWED_AR
    refused = session.query(AuditLog).filter_by(action="robot_client.refused").one()
    assert refused.after == {"action": READ, "reason": "action"}


def test_an_unknown_action_is_404(api_client: TestClient, token: str) -> None:
    assert _check(api_client, token, "submit_renewal").status_code == 404


def test_rotating_stops_the_old_token(api_client: TestClient, session: Session,
                                      token: str) -> None:
    r = api_client.post("/admin/robot-clients/masar_daily/rotate", headers=auth(ADMIN),
                        json={"days": 30})
    assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store"
    new = r.json()["token"]
    assert new != token
    assert _check(api_client, token).status_code == 401
    assert _check(api_client, new).status_code == 200
    rotated = session.query(AuditLog).filter_by(action="robot_client.rotate").one()
    assert token not in str(rotated.before) and new not in str(rotated.after)


def test_a_user_session_is_refused_on_batch_routes(api_client: TestClient, token: str) -> None:
    r = api_client.get(f"/api/v1/rpa/batch/{OPEN}/check", headers=auth(ADMIN))
    assert r.status_code == 401


def test_a_robot_token_is_refused_on_user_routes(api_client: TestClient, token: str) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    for path in ("/api/v1/me", "/api/v1/admin/robot-clients", "/api/v1/cases"):
        assert api_client.get(path, headers=headers).status_code == 401, path


# --- Tenants ----------------------------------------------------------------------------


def test_another_tenants_client_is_invisible(api_client: TestClient, session: Session,
                                             admin: str) -> None:
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    issued = svc.create(session, "other", audit.CLI, key="their_robot",
                        display_name_ar="روبوت آخر", actions=[OPEN])
    session.commit()
    assert api_client.get("/admin/robot-clients", headers=auth(ADMIN)).json() == []
    for verb in ("revoke", "rotate"):
        r = api_client.post(f"/admin/robot-clients/their_robot/{verb}", headers=auth(ADMIN),
                            json={} if verb == "rotate" else None)
        assert r.status_code == 404, verb
    client = svc.authenticate(session, issued.token, OPEN)     # its own tenant, never T
    assert client.tenant_id == "other"
    assert _check(api_client, issued.token).json()["client_key"] == "their_robot"


# --- Logs, rate limit, CLI ----------------------------------------------------------------


def test_the_token_never_reaches_a_log(api_client: TestClient, admin: str,
                                       caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    token = _create(api_client).json()["token"]
    _check(api_client, token)
    _check(api_client, token, READ)
    rotated = api_client.post("/admin/robot-clients/masar_daily/rotate", headers=auth(ADMIN),
                              json={}).json()["token"]
    _check(api_client, token)
    text = caplog.text + " ".join(str(r.args) for r in caplog.records)
    assert token not in text and rotated not in text
    assert svc.token_hash(token) not in text


def test_a_robot_client_is_rate_limited(api_client: TestClient, token: str,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ROBOT_BATCH", "2/minute")
    settings.cache_clear()
    assert [_check(api_client, token).status_code for _ in range(3)] == [200, 200, 429]


def test_the_cli_prints_the_token_once(session_factory, monkeypatch: pytest.MonkeyPatch,  # noqa: ANN001
                                       session: Session) -> None:
    import cli
    import cli_robot_clients
    monkeypatch.setattr(cli_robot_clients, "SessionLocal", session_factory)
    runner = CliRunner()
    made = runner.invoke(cli.cli, ["robot-client-create", "masar_cli", "--name", "روبوت",
                                   "--action", OPEN, "--action", READ, "--days", "90"])
    assert made.exit_code == 0, made.output
    row = session.query(RobotClient).filter_by(key="masar_cli").one()
    token = next(w for w in made.output.split() if w.startswith("bwr_"))
    assert row.token_hash == svc.token_hash(token) and row.actions == [OPEN, READ]
    listed = runner.invoke(cli.cli, ["robot-client-list"])
    assert "masar_cli" in listed.output and token not in listed.output
    assert runner.invoke(cli.cli, ["robot-client-revoke", "masar_cli"]).exit_code == 0
    bad = runner.invoke(cli.cli, ["robot-client-rotate", "masar_cli"])
    assert bad.exit_code == 1
    session.expire_all()
    assert session.query(AuditLog).filter_by(action="robot_client.revoke").one().actor == "cli"
