"""Renewal v5: the per-tenant switch (renewal stages design §6). The default stays v3 and
v4 keeps working; v5 is refused (409) with an Arabic list of what the tenant still lacks:
the Masar account and robots, the two v5 Balady robots (seeded inactive) and the Balady
submission robot. No network."""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AuditLog, Branch, RobotDefinition, Tenant
from app.services import renewal_version
from app.services.cases import open_due_cases
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.conftest import auth
from tests.test_renewal_switch import ADMIN, TODAY, URL, _case_of, _license, admin, masar_ready
from tests.v5 import V5_ACTIONS, v5_ready

__all__ = ["admin"]                 # the fixture of the v4 switch tests


def _put(api_client: TestClient, version: int):  # noqa: ANN202
    return api_client.put(f"{URL}/balady_renewal", json={"version": version},
                          headers=auth(ADMIN))


def test_v5_is_refused_with_the_arabic_list_of_what_is_missing(
        api_client: TestClient, session: Session, admin: str) -> None:
    r = _put(api_client, 5)
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail.startswith("لا يمكن تفعيل الإصدار 5 قبل إعداد:")
    for item in ("masar_main", "فتح طلب إفادة الإخلاء", "موافقة نفاذ في بلدي",
                 "إرفاق المستندات", "الدخول وتقديم"):
        assert item in detail, item
    row = session.query(AuditLog).filter_by(action="case_settings.renewal_version").one()
    assert row.outcome == "failed" and len(row.after["missing"]) >= 5
    assert renewal_version.choices(session, T)[0].version == 3      # nothing changed


def test_v5_needs_its_two_robots_activated_and_the_submission_robot(
        api_client: TestClient, session: Session, admin: str) -> None:
    masar_ready(session)                          # everything v4 needs; v5 robots inactive
    assert _put(api_client, 4).status_code == 200
    r = _put(api_client, 5)
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert "masar_main)" not in detail and "فتح طلب إفادة الإخلاء" not in detail
    assert "موافقة نفاذ في بلدي" in detail and "إرفاق المستندات" in detail
    assert "الدخول وتقديم" not in detail      # the seeded submission robot is active
    v5_ready_only = session.query(RobotDefinition).filter(
        RobotDefinition.tenant_id == T, RobotDefinition.action.in_(V5_ACTIONS))
    for d in v5_ready_only:
        d.is_active = True
    submit = session.query(RobotDefinition).filter_by(tenant_id=T, action="submit_renewal")
    for d in submit:
        d.is_active = False
    session.commit()
    r = _put(api_client, 5)
    assert r.status_code == 409 and "الدخول وتقديم" in r.json()["detail"]
    assert "إرفاق المستندات" not in r.json()["detail"]
    assert renewal_version.choices(session, T)[0].version == 4      # v4 still chosen
    for d in submit:
        d.is_active = True
    session.commit()
    r = _put(api_client, 5)
    assert r.status_code == 200 and r.json()["version"] == 5 and r.json()["default"] == 3


def test_v5_is_for_new_cases_only_and_the_switch_goes_back(
        api_client: TestClient, session: Session, admin: str, branch: Branch) -> None:
    old = _license(session, branch, "LIC-OLD")
    open_due_cases(session, today=TODAY)
    masar_ready(session)
    assert _put(api_client, 4).status_code == 200
    mid = _license(session, branch, "LIC-MID")
    open_due_cases(session, today=TODAY)
    v5_ready_robots = session.query(RobotDefinition).filter(
        RobotDefinition.tenant_id == T, RobotDefinition.action.in_(V5_ACTIONS))
    for d in v5_ready_robots:
        d.is_active = True
    session.commit()
    assert _put(api_client, 5).status_code == 200
    new = _license(session, branch, "LIC-NEW")
    open_due_cases(session, today=TODAY)
    session.expire_all()
    assert [_case_of(session, a).template.version for a in (old, mid, new)] == [3, 4, 5]
    assert len(_case_of(session, new).template.steps) == 14
    assert all(s.stage is None for a in (old, mid) for s in _case_of(session, a).template.steps)
    assert _put(api_client, 3).status_code == 200
    back = _license(session, branch, "LIC-BACK")
    open_due_cases(session, today=TODAY)
    assert _case_of(session, back).template.version == 3


def test_another_tenant_stays_on_v3_when_one_switches_to_v5(
        api_client: TestClient, session: Session, admin: str) -> None:
    v5_ready(session)
    assert _put(api_client, 5).status_code == 200
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    ensure_robot_setup(session, "other")
    assert [c.version for c in renewal_version.choices(session, "other")] == [3]
    inactive = session.query(RobotDefinition).filter(
        RobotDefinition.tenant_id == "other", RobotDefinition.action.in_(V5_ACTIONS))
    assert inactive.count() == 2 and not any(d.is_active for d in inactive)
