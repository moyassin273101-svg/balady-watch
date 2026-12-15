"""Branch management and the branch Excel import (docs/features/branches.md). Fake data only:
the repository is public, the owner imports the real file through the UI."""
import io
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, Case, Company, LicenseImport, Region, Tenant
from app.services.branch_import import COLUMNS
from app.services.case_opening import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T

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


def sheet(*rows: list[object], headers: list[str] | None = None) -> bytes:
    book = Workbook()
    book.active.append(headers or list(COLUMNS.values()))
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def upload(client: TestClient, data: bytes, who: str = GLOBAL) -> Response:
    return client.post("/api/v1/imports/branches", headers=auth(who),
                       files={"file": ("branches.xlsx", data, "application/octet-stream")})


def commit(client: TestClient, import_id: int, who: str = GLOBAL) -> Response:
    return client.post(f"/api/v1/imports/branches/{import_id}/commit", headers=auth(who))


def audit_actions(session: Session) -> list[str]:
    session.expire_all()
    return [a.action for a in session.query(AuditLog).order_by(AuditLog.id)]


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
                      expiry_date=date.today() + timedelta(days=20), status="active"))
    session.commit()
    [case] = open_due_cases(session, date.today())
    refused = patch(api_client, org["ryd"], ADMIN, is_active=False)
    assert refused.status_code == 409 and refused.json()["code"] == "branch_has_running_cases"
    case.state = "closed"
    session.commit()
    assert patch(api_client, org["ryd"], ADMIN, is_active=False).status_code == 200


def test_a_deactivated_branch_gets_no_new_case_or_license(
        api_client: TestClient, session: Session, org: dict) -> None:
    session.add(Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-1",
                      expiry_date=date.today() + timedelta(days=20), status="active"))
    session.get(Branch, org["ryd"]).is_active = False
    session.commit()
    assert open_due_cases(session, date.today()) == []
    assert session.query(Case).count() == 0
    r = api_client.post("/api/v1/licenses/extract", data={"branch_code": "TST-001"},
                        headers=auth(OFFICER),
                        files={"file": ("c.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 409 and r.json()["code"] == "branch_inactive"


# --- Excel import ---------------------------------------------------------------------------


def test_preview_then_commit_creates_and_updates(api_client: TestClient, session: Session,
                                                 org: dict) -> None:
    data = sheet(["TST-010", "فرع جديد", "مدينة د", "central"],
                 ["TST-001", "فرع أ", "مدينة هـ", ""],            # city changes only
                 ["TST-002", "فرع ب", "", "الغربية"],             # same: unchanged
                 ["TST-011", "", "", ""],                         # new without a name
                 ["TST-010", "مكرر", "", ""],                     # twice in the file
                 ["TST-012", "فرع", "", "nowhere"],               # unknown region
                 ["=1+1", "فرع", "", ""])                         # formula
    r = upload(api_client, data)
    assert r.status_code == 201, r.text
    preview = r.json()
    assert preview["counts"] == {"rows": 7, "valid": 3, "invalid": 4, "create": 1,
                                 "update": 1, "unchanged": 1}
    rows = {p["row"]: p for p in preview["rows"]}
    assert (rows[2]["action"], rows[2]["region_code"]) == ("create", "central")
    assert (rows[3]["action"], rows[3]["changes"]) == ("update", ["city"])
    assert rows[4]["action"] == "unchanged"
    assert all(rows[n]["reasons"] for n in (5, 6, 7, 8))
    assert session.query(Branch).count() == 2                       # nothing written yet
    done = commit(api_client, preview["import_id"])
    assert done.status_code == 200 and done.json()["counts"] == preview["counts"]
    session.expire_all()
    new = session.query(Branch).filter_by(code="TST-010").one()
    assert (new.name, new.region_id, new.is_active) == ("فرع جديد", org["central"], True)
    assert session.get(Branch, org["ryd"]).city == "مدينة هـ"
    actions = audit_actions(session)
    assert actions.count("branch.create") == 1 and actions.count("branch.update") == 1
    assert actions.count("branch.import") == 1 and "branch.import_preview" in actions
    again = commit(api_client, preview["import_id"])                # lost answer: asked again
    assert again.json() == done.json() and audit_actions(session).count("branch.import") == 1


def test_the_import_keeps_the_scope(api_client: TestClient, session: Session,
                                    org: dict) -> None:
    data = sheet(["TST-002", "اسم آخر", "", ""], ["TST-020", "فرع", "", "western"],
                 ["TST-021", "فرع", "", "central"], ["TST-001", "فرع أ", "", "western"])
    rows = {p["row"]: p for p in upload(api_client, data, CENTRAL).json()["rows"]}
    assert [rows[n]["valid"] for n in (2, 3, 4, 5)] == [False, False, True, False]
    assert rows[2]["reasons"] == ["لا يمكنك إضافة هذا الفرع أو تعديله"]
    for who in (OFFICER, VIEWER):
        assert upload(api_client, data, who).status_code == 403
    assert api_client.get("/api/v1/imports/branches/template",
                          headers=auth(OFFICER)).status_code == 403


def test_the_commit_refuses_a_changed_plan_and_another_users_import(
        api_client: TestClient, session: Session, org: dict) -> None:
    import_id = upload(api_client, sheet(["TST-030", "فرع", "", ""])).json()["import_id"]
    assert commit(api_client, import_id, ADMIN).status_code == 200    # admin: any import
    assert session.query(Branch).filter_by(code="TST-030").count() == 1
    other = upload(api_client, sheet(["TST-031", "فرع", "", ""])).json()["import_id"]
    assert commit(api_client, other, CENTRAL).status_code == 404
    session.add(Branch(tenant_id=T, company_id=session.query(Company).first().id,
                       code="TST-031", name="سبقه"))
    session.commit()
    changed = commit(api_client, other)
    assert changed.status_code == 409 and changed.json()["code"] == "import_changed"
    expired = upload(api_client, sheet(["TST-032", "فرع", "", ""])).json()["import_id"]
    session.query(LicenseImport).filter_by(id=expired).update(
        {"expires_at": datetime.utcnow() - timedelta(minutes=1)})
    session.commit()
    assert commit(api_client, expired).json()["code"] == "import_expired"


def test_branch_and_license_imports_do_not_mix(api_client: TestClient, session: Session,
                                               org: dict) -> None:
    import_id = upload(api_client, sheet(["TST-040", "فرع", "", ""])).json()["import_id"]
    assert api_client.get(f"/api/v1/imports/{import_id}",
                          headers=auth(GLOBAL)).status_code == 404
    assert api_client.post(f"/api/v1/imports/{import_id}/commit",
                           headers=auth(GLOBAL)).status_code == 404
    assert session.query(Branch).filter_by(code="TST-040").count() == 0
    assert api_client.get(f"/api/v1/imports/branches/{import_id}",
                          headers=auth(GLOBAL)).status_code == 200


def test_duplicates_regions_and_preview_limits(api_client: TestClient, session: Session,
                                               org: dict) -> None:
    session.add(Region(tenant_id=T, code="north", name="central"))   # a name equal to a code
    session.commit()
    rows = upload(api_client, sheet(["TST-060", "فرع", "", "nowhere"],
                                    ["TST-060", "فرع", "", ""],
                                    ["TST-061", "فرع", "", "central"])).json()["rows"]
    assert not rows[0]["valid"] and "مكرَّر" in rows[1]["reasons"][0]
    assert rows[2]["region_code"] == "central"                        # the code wins
    licenses = api_client.post(
        "/api/v1/imports/licenses", headers=auth(GLOBAL),
        files={"file": ("l.xlsx", sheet(headers=["كود الفرع", "اسم الفرع", "المدينة",
                                                  "نوع الترخيص", "رقم الترخيص",
                                                  "تاريخ الانتهاء"]),
                        "application/octet-stream")})
    assert licenses.status_code == 201, licenses.text
    for _ in range(6):
        upload(api_client, sheet(["TST-062", "فرع", "", ""]))
    assert session.get(LicenseImport, licenses.json()["import_id"]) is not None


def test_the_file_is_checked_like_the_license_import(api_client: TestClient,
                                                     org: dict) -> None:
    assert upload(api_client, b"not a zip").status_code == 415
    missing = upload(api_client, sheet(["TST-050"], headers=["كود الفرع"]))
    assert missing.status_code == 422 and "أعمدة ناقصة" in missing.json()["detail"]
    template = api_client.get("/api/v1/imports/branches/template", headers=auth(GLOBAL))
    assert template.status_code == 200 and template.content.startswith(b"PK")
    assert upload(api_client, template.content).json()["counts"]["rows"] == 0
