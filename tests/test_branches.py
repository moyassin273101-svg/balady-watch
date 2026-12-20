"""Branch management (docs/features/branches.md). Fake data only: the repository is public.
The master sheet import: tests/test_master_import.py."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, Case, Company, Region, Tenant
from app.services.case_opening import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today

from .conftest import auth

ADMIN, GLOBAL, CENTRAL, ONE, OFFICER, VIEWER = (
    "admin@br.test", "manager@br.test", "central@br.test", "one@br.test",
    "officer@br.test", "viewer@br.test")


@pytest.fixture
def org(session: Session, grant) -> dict:  # noqa: ANN001
    co = Company(tenant_id=T, name="Test Retail")
    central = Region(tenant_id=T, code="central", name="الوسطى")
    western = Region(tenant_id=T, code="western", name="الغربية")
    session.add_all([co, central, western])
    session.flush()
    ryd = Branch(tenant_id=T, company_id=co.id, code="TST-001", name="فرع أ", city="مدينة أ",
                 region_id=central.id)
    jed = Branch(tenant_id=T, company_id=co.id, code="TST-002", name="فرع ب",
                 region_id=western.id)
    session.add_all([ryd, jed])
    session.commit()
    grant(ADMIN, "admin")
    grant(GLOBAL, "licensing_manager")
    grant(CENTRAL, "licensing_manager", "region", "central")
    grant(ONE, "licensing_manager", "branch", "TST-001")
    grant(OFFICER, "branch_officer", "branch", "TST-001")
    grant(VIEWER, "viewer")
    return {"central": central.id, "western": western.id, "ryd": ryd.id, "jed": jed.id}


def post(client: TestClient, who: str, **body: object) -> Response:
    return client.post("/api/v1/branches", json=body, headers=auth(who))


def patch(client: TestClient, branch_id: int, who: str, **body: object) -> Response:
    return client.patch(f"/api/v1/branches/{branch_id}", json=body, headers=auth(who))


# --- Create, edit, deactivate -------------------------------------------------------------


def test_create_is_scoped_and_audited(api_client: TestClient, session: Session,
                                      org: dict) -> None:
    r = post(api_client, CENTRAL, code="TST-003", name="فرع ج", city="مدينة ج",
             region_id=org["central"])
    assert r.status_code == 201, r.text
    assert (r.json()["code"], r.json()["is_active"], r.json()["region_id"]) == (
        "TST-003", True, org["central"])
    log = session.query(AuditLog).filter_by(action="branch.create").one()
    assert (log.actor, log.after["code"]) == (CENTRAL, "TST-003")
    # a region manager creates only in their region; a branch manager not at all
    assert post(api_client, CENTRAL, code="TST-004", name="x",
                region_id=org["western"]).status_code == 403
    assert post(api_client, CENTRAL, code="TST-004", name="x").status_code == 403
    assert post(api_client, ONE, code="TST-004", name="x",
                region_id=org["central"]).status_code == 403
    for who in (OFFICER, VIEWER):
        assert post(api_client, who, code="TST-004", name="x").status_code == 403
    assert api_client.post("/api/v1/branches", json={"code": "X", "name": "x"}
                           ).status_code == 401
    assert post(api_client, GLOBAL, code="TST-004", name="فرع د").status_code == 201


def test_create_refuses_bad_input(api_client: TestClient, session: Session, org: dict) -> None:
    taken = post(api_client, ADMIN, code="TST-001", name="x")
    assert taken.status_code == 409 and taken.json()["code"] == "branch_code_taken"
    for body in ({"code": "", "name": "x"}, {"code": " A", "name": "x"},
                 {"code": "A" * 65, "name": "x"}, {"code": "A", "name": ""},
                 {"code": "A", "name": "x", "tenant_id": "other"},
                 {"code": "A", "name": "x", "is_active": False},
                 {"code": "A", "name": "x", "region_id": 999_999}):
        assert post(api_client, ADMIN, **body).status_code == 422, body
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    theirs = Region(tenant_id="other", code="far", name="بعيدة")
    session.add(theirs)
    session.commit()
    assert post(api_client, ADMIN, code="A", name="x", region_id=theirs.id).status_code == 422


def test_edit_and_deactivate_are_scoped(api_client: TestClient, session: Session,
                                        org: dict) -> None:
    r = patch(api_client, org["ryd"], ONE, name="فرع أ الجديد", city="")
    assert r.status_code == 200 and (r.json()["name"], r.json()["city"]) == (
        "فرع أ الجديد", None)
    log = session.query(AuditLog).filter_by(action="branch.update").one()
    assert (log.before["name"], log.after["name"]) == ("فرع أ", "فرع أ الجديد")
    # outside the scope it does not exist; a move needs the right on the target region
    assert patch(api_client, org["jed"], ONE, name="x").status_code == 404
    assert patch(api_client, org["jed"], CENTRAL, name="x").status_code == 404
    assert patch(api_client, org["ryd"], CENTRAL, region_id=org["western"]).status_code == 403
    for who in (OFFICER, VIEWER):
        assert patch(api_client, org["ryd"], who, name="x").status_code == 403
    for body in ({"code": "NEW"}, {"name": None}, {"is_active": None}, {"name": ""}):
        assert patch(api_client, org["ryd"], ADMIN, **body).status_code == 422, body
    assert api_client.delete(f"/api/v1/branches/{org['ryd']}",
                             headers=auth(ADMIN)).status_code == 405
    r = patch(api_client, org["ryd"], GLOBAL, is_active=False)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert session.get(Branch, org["ryd"]) is not None                 # never deleted
    listed = api_client.get("/api/v1/branches", headers=auth(ADMIN)).json()
    assert [b["code"] for b in listed] == ["TST-002"]
    every = api_client.get("/api/v1/branches/details", headers=auth(ADMIN)).json()
    assert [(b["code"], b["is_active"]) for b in every] == [("TST-001", False),
                                                           ("TST-002", True)]
    mine = api_client.get("/api/v1/branches/details", headers=auth(OFFICER)).json()
    assert [b["code"] for b in mine] == ["TST-001"]                  # scoped
    active = api_client.get("/api/v1/branches/details", params={"include_inactive": False},
                            headers=auth(ADMIN)).json()
    assert [b["code"] for b in active] == ["TST-002"]
    assert api_client.get(f"/api/v1/branches/{org['ryd']}",
                          headers=auth(OFFICER)).json()["is_active"] is False
    assert api_client.get(f"/api/v1/branches/{org['jed']}",
                          headers=auth(OFFICER)).status_code == 404
    assert patch(api_client, org["ryd"], GLOBAL, is_active=True).json()["is_active"] is True


def test_a_branch_with_a_running_case_is_not_deactivated(
        api_client: TestClient, session: Session, org: dict) -> None:
    session.add(Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-1",
                      expiry_date=riyadh_today() + timedelta(days=20), status="active"))
    session.commit()
    [case] = open_due_cases(session, riyadh_today())
    refused = patch(api_client, org["ryd"], ADMIN, is_active=False)
    assert refused.status_code == 409 and refused.json()["code"] == "branch_has_running_cases"
    case.state = "closed"
    session.commit()
    assert patch(api_client, org["ryd"], ADMIN, is_active=False).status_code == 200


def test_a_deactivated_branch_gets_no_new_case_or_license(
        api_client: TestClient, session: Session, org: dict) -> None:
    session.add(Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-1",
                      expiry_date=riyadh_today() + timedelta(days=20), status="active"))
    session.get(Branch, org["ryd"]).is_active = False
    session.commit()
    assert open_due_cases(session, riyadh_today()) == []
    assert session.query(Case).count() == 0
    r = api_client.post("/api/v1/licenses/extract", data={"branch_code": "TST-001"},
                        headers=auth(OFFICER),
                        files={"file": ("c.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 409 and r.json()["code"] == "branch_inactive"
