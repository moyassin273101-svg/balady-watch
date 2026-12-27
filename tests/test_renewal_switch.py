"""The per-tenant switch of the Balady renewal version (renewal v4 design §a): v3 by
default, v4 only with the Masar account and its two batch robots, audited, and only for
cases opened after the switch."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from app.models import Asset, AuditLog, Branch, Case, PortalAccount, RobotDefinition, Tenant
from app.services.cases import open_due_cases
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.conftest import auth

ADMIN, MANAGER = "admin@deraah.test", "manager@deraah.test"
URL = "/api/v1/admin/renewal-versions"
TODAY = date(2026, 12, 21)


def masar_ready(session: Session, tid: str = T) -> None:
    """The Masar account (an admin adds it) and the adapter's batch robots on it."""
    session.add(PortalAccount(tenant_id=tid, key="masar_main", portal="masar",
                              display_name_ar="حساب مسار", credential_asset="BW_Portal_masar_main"))
    session.flush()
    ensure_robot_setup(session, tid)
    session.commit()


def _license(session: Session, branch: Branch, number: str, tid: str = T) -> Asset:
    asset = Asset(tenant_id=tid, branch_id=branch.id, kind="balady", number=number,
                  expiry_date=date(2027, 2, 1))
    session.add(asset)
    session.commit()
    return asset


def _case_of(session: Session, asset: Asset) -> Case:
    return session.query(Case).filter_by(asset_id=asset.id).one()


@pytest.fixture
def admin(grant) -> str:  # noqa: ANN001
    grant(ADMIN, "admin")
    return ADMIN


def test_v3_by_default(api_client: TestClient, admin: str) -> None:
    r = api_client.get(URL, headers=auth(admin))
    assert r.status_code == 200
    assert r.json() == [{"template_kind": "balady_renewal", "version": 3, "versions": [3, 4, 5],
                         "default": 3, "updated_at": None}]


def test_v4_is_refused_without_the_masar_account_and_robots(
        api_client: TestClient, session: Session, admin: str) -> None:
    r = api_client.put(f"{URL}/balady_renewal", json={"version": 4}, headers=auth(admin))
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert "masar_main" in detail and "فتح طلب إفادة الإخلاء" in detail
    assert "انتظار إفادة الإخلاء" in detail
    row = session.query(AuditLog).filter_by(action="case_settings.renewal_version").one()
    assert row.outcome == "failed" and row.actor == ADMIN
    session.add(PortalAccount(tenant_id=T, key="masar_main", portal="masar",
                              display_name_ar="حساب مسار", credential_asset="x"))
    session.commit()                              # the account alone: the robots still missing
    r = api_client.put(f"{URL}/balady_renewal", json={"version": 4}, headers=auth(admin))
    assert r.status_code == 409 and "masar_main)" not in r.json()["detail"]
    ensure_robot_setup(session, T)
    for d in session.query(RobotDefinition).filter_by(account_key="masar_main"):
        d.is_active = False                       # an inactive robot does not count
    session.commit()
    assert api_client.put(f"{URL}/balady_renewal", json={"version": 4},
                          headers=auth(admin)).status_code == 409


@pytest.mark.parametrize(("path", "body", "status"), [
    ("balady_renewal", {"version": 6}, 422),
    ("balady_renewal", {"version": 4, "tenant_id": "other"}, 422),     # extra field
    ("balady_suspension_lift", {"version": 1}, 404),                   # one version only
    ("nothing_here", {"version": 3}, 404),
])
def test_bad_requests(api_client: TestClient, admin: str, path: str, body: dict,
                      status: int) -> None:
    assert api_client.put(f"{URL}/{path}", json=body, headers=auth(admin)).status_code == status


def test_only_an_admin(api_client: TestClient, grant) -> None:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    assert api_client.get(URL, headers=auth(MANAGER)).status_code == 403
    assert api_client.put(f"{URL}/balady_renewal", json={"version": 3},
                          headers=auth(MANAGER)).status_code == 403
    assert api_client.get(URL).status_code == 401


def test_the_switch_affects_new_cases_only_and_can_go_back(
        api_client: TestClient, session: Session, admin: str, branch: Branch) -> None:
    old = _license(session, branch, "LIC-OLD")
    open_due_cases(session, today=TODAY)
    assert _case_of(session, old).template.version == 3
    masar_ready(session)
    r = api_client.put(f"{URL}/balady_renewal", json={"version": 4}, headers=auth(admin))
    assert r.status_code == 200 and r.json()["version"] == 4 and r.json()["updated_at"]
    row = session.query(AuditLog).filter_by(action="case_settings.renewal_version",
                                            outcome="success").one()
    assert (row.before["version"], row.after["version"], row.actor) == (3, 4, ADMIN)
    new = _license(session, branch, "LIC-NEW")
    open_due_cases(session, today=TODAY)
    v4 = _case_of(session, new)
    assert v4.template.version == 4
    assert [t.step.key for t in v4.tasks] == ["masar_clearance_request"]
    session.expire_all()
    assert _case_of(session, old).template.version == 3          # the open v3 case stays
    assert api_client.put(f"{URL}/balady_renewal", json={"version": 3},
                          headers=auth(admin)).status_code == 200
    back = _license(session, branch, "LIC-BACK")
    open_due_cases(session, today=TODAY)
    assert _case_of(session, back).template.version == 3
    assert _case_of(session, new).template.version == 4          # the open v4 case stays


def test_another_tenant_keeps_v3(api_client: TestClient, session: Session, admin: str,
                                 branch: Branch) -> None:
    masar_ready(session)
    assert api_client.put(f"{URL}/balady_renewal", json={"version": 4},
                          headers=auth(admin)).status_code == 200
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    from app.services import renewal_version
    assert [c.version for c in renewal_version.choices(session, "other")] == [3]


def test_the_cli(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import cli
    monkeypatch.setattr(cli, "SessionLocal", lambda: session, raising=False)
    import cli_renewal
    monkeypatch.setattr(cli_renewal, "SessionLocal", lambda: _Keep(session))
    runner = CliRunner()
    refused = runner.invoke(cli.cli, ["renewal-version", "balady_renewal", "4"])
    assert refused.exit_code == 1 and "masar_main" in refused.output
    masar_ready(session)
    done = runner.invoke(cli.cli, ["renewal-version", "balady_renewal", "4"])
    assert done.exit_code == 0, done.output
    assert "balady_renewal: 4" in done.output
    assert session.query(AuditLog).filter_by(action="case_settings.renewal_version",
                                             actor="cli", outcome="success").count() == 1


class _Keep:
    """The test session as a context manager that is not closed at the end."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def __enter__(self) -> Session:
        return self.session

    def __exit__(self, *exc: object) -> None:
        return None


def test_a_robot_with_the_wrong_action_does_not_count(
        api_client: TestClient, session: Session, admin: str) -> None:
    """The batch work route picks robots by action: a robot on the right step and account
    with another action would never be claimed, so v4 stays refused."""
    masar_ready(session)
    reply = session.query(RobotDefinition).filter_by(action="masar_read_reply").one()
    reply.action, reply.uipath_process_name = "masar_open_request", "Masar_Other"
    session.commit()                             # on the reply step, but the opening action
    r = api_client.put(f"{URL}/balady_renewal", json={"version": 4}, headers=auth(admin))
    assert r.status_code == 409 and "انتظار إفادة الإخلاء" in r.json()["detail"]
