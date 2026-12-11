"""Rule 12 (AGENTS.md "Security non-negotiables"), beyond roles: branch scope, tenants and
mass assignment.

Documented answer (docs/SECURITY.md): an object outside the caller's branch scope or tenant
is a 404 with the same Arabic message as a missing one, so its existence does not leak. A 403
means the caller's role lacks the action altogether (test_authz_matrix.py).
"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Asset, Branch, Company, Region, RobotRun, Task, Tenant, User, UserRole
from app.services.cases import open_due_cases
from app.services.demo import DEMO_ADMIN, demo_seed
from app.tenancy import DEFAULT_TENANT_ID
from app.timeutil import riyadh_today
from tests.conftest import auth

MANAGER = "scoped.manager@matrix.test"           # licensing_manager, branch RYD-001
OPERATOR = "scoped.operator@matrix.test"         # robot_operator, branch RYD-001
PDF = b"%PDF-1.4\n%%EOF\n"


@pytest.fixture
def world(session: Session, memory_storage: object, grant) -> dict[str, int]:  # noqa: ANN001
    """The demo (cases in five branches) and two users scoped to RYD-001."""
    ids = demo_seed(session)
    grant(MANAGER, "licensing_manager", "branch", "RYD-001")
    grant(OPERATOR, "robot_operator", "branch", "RYD-001")
    other = ids["BRD-006"]
    ids["task"] = session.query(Task).filter(Task.case_id == other,
                                             Task.state != "done").first().id
    ids["run"] = session.query(RobotRun).filter_by(case_id=ids["JBL-003"]).first().id
    return ids


# (user, method, path, request kwargs): objects of branches outside RYD-001
OUT_OF_SCOPE = [
    (who, "GET", path, {}) for who in (MANAGER, OPERATOR)
    for path in ("/cases/{JBL-003}", "/cases/{JBL-003}/agent-steps",
                 "/cases/{JBL-003}/robot-runs", "/cases/{JBL-003}/events/stream")
] + [
    (MANAGER, "POST", "/tasks/{task}/complete", {"json": {}}),
    (MANAGER, "POST", "/tasks/{task}/decide", {"json": {"decision": "approve"}}),
    (MANAGER, "POST", "/robot-runs/{run}/cancel", {}),
    (MANAGER, "POST", "/documents", {"data": {"case_id": "{BRD-006}"},
                                     "files": {"file": ("a.pdf", PDF)}}),
    (MANAGER, "POST", "/licenses/upload", {"data": {"branch_code": "JBL-003"},
                                           "files": {"file": ("a.pdf", PDF)}}),
    (OPERATOR, "POST", "/tasks/{task}/robot-run", {"json": {}}),
    (OPERATOR, "POST", "/robot-runs/{run}/launch", {}),
    (OPERATOR, "POST", "/robot-runs/{run}/cancel", {}),
    (OPERATOR, "POST", "/robot-runs/{run}/heartbeat", {"json": {"token": "x"}}),
]


def _fill(text: str, ids: dict[str, int]) -> str:
    for key, value in ids.items():
        text = text.replace("{" + key + "}", str(value))
    return text


@pytest.mark.parametrize(("who", "method", "path", "kwargs"), OUT_OF_SCOPE,
                         ids=[f"{w.split('.')[1][:8]}-{m}-{p}" for w, m, p, _ in OUT_OF_SCOPE])
def test_an_object_of_another_branch_is_not_found(api_client: TestClient, world: dict[str, int],
                                                   who: str, method: str, path: str,
                                                   kwargs: dict) -> None:
    kwargs = dict(kwargs)
    if "data" in kwargs:
        kwargs["data"] = {k: _fill(v, world) for k, v in kwargs["data"].items()}
    r = api_client.request(method, _fill(path, world), headers=auth(who), **kwargs)
    assert r.status_code == 404, r.text


@pytest.mark.parametrize("who", [MANAGER, OPERATOR])
@pytest.mark.parametrize("path", ["/cases", "/assets", "/licenses", "/branches"])
def test_lists_hold_only_the_branch_in_scope(api_client: TestClient, world: dict[str, int],
                                             who: str, path: str) -> None:
    r = api_client.get(path, params={"limit": 200} if path != "/branches" else {},
                       headers=auth(who))
    assert r.status_code == 200, r.text
    codes = {row.get("branch_code", row.get("code")) for row in r.json()}
    assert codes == {"RYD-001"}, codes


# --- Tenants --------------------------------------------------------------------------

OTHER = "other-co"


@pytest.fixture
def other_tenant(session: Session, world: dict[str, int]) -> dict[str, int]:
    """A second tenant with a region, a branch, an asset due for renewal, its case and a user."""
    session.add(Tenant(id=OTHER, name="Other"))
    session.flush()
    company = Company(tenant_id=OTHER, name="Other Co")
    region = Region(tenant_id=OTHER, code="zz-region", name="zz")
    session.add_all([company, region])
    session.flush()
    branch = Branch(tenant_id=OTHER, company_id=company.id, code="ZZ-001", name="zz",
                    region_id=region.id)
    session.add(branch)
    session.flush()
    session.add(Asset(tenant_id=OTHER, branch_id=branch.id, kind="balady", number="ZZ-BAL",
                      expiry_date=riyadh_today() + timedelta(days=20), status="active"))
    session.add(User(tenant_id=OTHER, email="zz@other.test", is_active=True))
    session.commit()
    [case] = open_due_cases(session, tenant_id=OTHER)
    return {"case": case.id, "branch": branch.id}


def test_another_tenants_case_is_not_found(api_client: TestClient,
                                           other_tenant: dict[str, int]) -> None:
    for path in ("/cases/{c}", "/cases/{c}/agent-steps", "/cases/{c}/robot-runs"):
        r = api_client.get(path.format(c=other_tenant["case"]), headers=auth(DEMO_ADMIN))
        assert r.status_code == 404, (path, r.text)


@pytest.mark.parametrize(("path", "field", "value"), [
    ("/cases", "branch_code", "ZZ-001"), ("/assets", "number", "ZZ-BAL"),
    ("/licenses", "number", "ZZ-BAL"), ("/branches", "code", "ZZ-001"),
    ("/regions", "code", "zz-region"), ("/admin/users", "email", "zz@other.test"),
])
def test_lists_never_return_another_tenants_rows(api_client: TestClient,
                                                 other_tenant: dict[str, int], path: str,
                                                 field: str, value: str) -> None:
    r = api_client.get(path, headers=auth(DEMO_ADMIN))
    assert r.status_code == 200, r.text
    assert value not in {row.get(field) for row in r.json()}
    assert r.json(), "the list itself must not be empty, or the check proves nothing"


# --- Mass assignment ------------------------------------------------------------------

def test_creating_a_user_ignores_tenant_role_and_state_fields(api_client: TestClient,
                                                              session: Session,
                                                              world: dict[str, int]) -> None:
    r = api_client.post("/admin/users", headers=auth(DEMO_ADMIN), json={
        "email": "new@matrix.test", "tenant_id": OTHER, "is_active": False, "id": 999999,
        "roles": [{"role": "admin"}], "keycloak_sub": "kc-stolen"})
    assert r.status_code == 201, r.text
    user = session.query(User).filter_by(email="new@matrix.test").one()
    assert (user.tenant_id, user.is_active, user.keycloak_sub) == (DEFAULT_TENANT_ID, True, None)
    assert user.id != 999999
    assert session.query(UserRole).filter_by(user_id=user.id).count() == 0


def test_a_grant_goes_to_the_user_in_the_path_and_the_callers_tenant(
        api_client: TestClient, session: Session, world: dict[str, int]) -> None:
    target = session.query(User).filter_by(email=MANAGER).one()
    admin = session.query(User).filter_by(email=DEMO_ADMIN).one()
    r = api_client.post(f"/admin/users/{target.id}/roles", headers=auth(DEMO_ADMIN), json={
        "role": "viewer", "tenant_id": OTHER, "user_id": admin.id, "granted_by": target.id})
    assert r.status_code == 201, r.text
    grant = session.get(UserRole, r.json()["id"])
    assert (grant.user_id, grant.tenant_id) == (target.id, DEFAULT_TENANT_ID)


def test_robot_definitions_refuse_unknown_fields(api_client: TestClient,
                                                 world: dict[str, int]) -> None:
    r = api_client.post("/admin/robot-definitions", headers=auth(DEMO_ADMIN),
                        json={"tenant_id": OTHER})
    assert r.status_code == 422
    assert any(i["type"] == "extra_forbidden" and i["loc"][-1] == "tenant_id"
               for i in r.json()["detail"]), r.text


def test_completing_a_task_ignores_who_did_it(api_client: TestClient, session: Session,
                                              world: dict[str, int]) -> None:
    """completed_by/assignee_id/state/tenant come from the token and the engine, never the
    body. The accountant's payment step needs evidence and no agent check: "done" at once."""
    accountant = "accountant@deraah.test"
    task = session.query(Task).filter(Task.case_id == world["BRD-006"],
                                      Task.state == "assigned").one()
    owner = session.get(User, task.assignee_id)
    assert owner.email == accountant
    doc = api_client.post("/documents", headers=auth(accountant),
                          data={"case_id": str(world["BRD-006"])},
                          files={"file": ("receipt.pdf", PDF)})
    assert doc.status_code == 201, doc.text
    admin = session.query(User).filter_by(email=DEMO_ADMIN).one()
    r = api_client.post(f"/tasks/{task.id}/complete", headers=auth(accountant), json={
        "evidence_file_id": doc.json()["id"], "completed_by": admin.id,
        "assignee_id": admin.id, "tenant_id": OTHER, "state": "submitted", "case_id": 1})
    assert r.status_code == 200, r.text
    session.expire_all()
    task = session.get(Task, task.id)
    assert (task.state, task.completed_by, task.assignee_id, task.tenant_id) == (
        "done", owner.id, owner.id, DEFAULT_TENANT_ID)
    assert task.case_id == world["BRD-006"]
