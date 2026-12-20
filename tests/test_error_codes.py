"""Two things the web asked for (license intake screens): one license by id, and a
machine-readable `code` next to the Arabic sentence on the refusals a screen branches on."""
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.errors import ERROR_CODES
from app.models import Asset, Branch, Case, LicenseDraft, LicenseImport, Tenant
from app.services.case_opening import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now

from . import test_import_api as imports
from . import test_license_intake as intake
from .conftest import auth
from .test_license_intake import ADMIN, OFFICER, VIEWER, confirm, extract

people = intake.people
reads = intake.reads
FAR = "far@codes.test"


def coded(response, status: int, code: str) -> None:  # noqa: ANN001
    """The refusal keeps its Arabic sentence and adds exactly the code."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"detail", "code"} and body["code"] == code
    assert body["code"] in ERROR_CODES and body["detail"].strip()


# --- Codes -----------------------------------------------------------------------------------


def test_draft_refusals_carry_their_codes(api_client: TestClient, session: Session, people,  # noqa: ANN001
                                          reads, memory_storage) -> None:  # noqa: ANN001
    draft_id = extract(api_client).json()["draft_id"]
    assert confirm(api_client, draft_id).status_code == 201
    again = extract(api_client).json()["draft_id"]
    coded(confirm(api_client, again), 409, "license_unchanged")
    session.query(LicenseDraft).filter_by(id=again).update(
        {"expires_at": utc_now() - timedelta(seconds=1)})
    session.commit()
    coded(confirm(api_client, again), 410, "draft_expired")
    coded(api_client.get(f"/api/v1/licenses/drafts/{again}", headers=auth(OFFICER)),
          410, "draft_expired")


def test_the_case_decision_refusal_says_so_in_its_code(
        api_client: TestClient, session: Session, people, reads, memory_storage) -> None:  # noqa: ANN001
    branch = session.query(Branch).filter_by(code="RYD-001").one()
    old = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                expiry_date=riyadh_today() + timedelta(days=80))
    session.add(old)
    session.flush()
    [case] = open_due_cases(session, riyadh_today())
    session.commit()
    draft_id = extract(api_client, who=ADMIN).json()["draft_id"]
    earlier = (riyadh_today() + timedelta(days=40)).isoformat()      # not later: a decision
    coded(confirm(api_client, draft_id, who=ADMIN, expiry_date=earlier),
          409, "case_decision_required")
    session.expire_all()
    assert session.get(Case, case.id).state == "open" and session.query(Asset).count() == 1
    done = confirm(api_client, draft_id, who=ADMIN, expiry_date=earlier, case_action="cancel")
    assert done.status_code == 201


def test_import_refusals_carry_their_codes(api_client: TestClient, session: Session,
                                           branch: Branch, grant) -> None:  # noqa: ANN001
    grant(imports.GLOBAL, "licensing_manager")
    data = imports.sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", imports.LATER])
    first = imports.upload(api_client, data).json()["import_id"]
    session.add(Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                      expiry_date=riyadh_today() + timedelta(days=100)))
    session.commit()
    coded(imports.commit(api_client, first), 409, "import_changed")
    second = imports.upload(api_client, data).json()["import_id"]
    done = imports.commit(api_client, second)
    assert done.status_code == 200
    assert imports.commit(api_client, second).json() == done.json()        # asked again
    coded(api_client.get(f"/api/v1/imports/{second}", headers=auth(imports.GLOBAL)),
          409, "import_already_committed")
    third = imports.upload(api_client, data).json()["import_id"]
    session.query(LicenseImport).filter_by(id=third).update(
        {"expires_at": utc_now() - timedelta(minutes=1)})
    session.commit()
    coded(imports.commit(api_client, third), 410, "import_expired")


def test_other_errors_keep_their_shape(api_client: TestClient, people) -> None:  # noqa: ANN001
    missing = api_client.get("/api/v1/assets/999999", headers=auth(ADMIN))
    assert missing.status_code == 404 and set(missing.json()) == {"detail"}
    from api.errors import CodedError, refusal
    assert isinstance(refusal(409, "نص", "draft_expired"), CodedError)
    for status, code in ((403, "draft_expired"), (429, "draft_expired"), (409, "unknown")):
        assert not isinstance(refusal(status, "نص", code), CodedError)   # 403 stays audited
    schema = api_client.get("/openapi.json").json()["components"]["schemas"]["ErrorOut"]
    assert "code" in schema["properties"] and schema["required"] == ["detail"]
    assert all(code in schema["properties"]["code"]["description"] for code in ERROR_CODES)


# --- One license by id ------------------------------------------------------------------------


def test_one_license_by_id_matches_the_list_and_keeps_the_scope(
        api_client: TestClient, session: Session, people, branch: Branch, grant) -> None:  # noqa: ANN001
    far = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014", name="فرع التحلية")
    session.add_all([far, Tenant(id="other", name="Other")])
    session.flush()
    grant(FAR, "licensing_manager", "branch", far.code)
    old = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                expiry_date=riyadh_today() + timedelta(days=20))
    theirs = Asset(tenant_id=T, branch_id=far.id, kind="balady", number="B-2",
                   expiry_date=riyadh_today() + timedelta(days=300))
    session.add_all([old, theirs])
    session.flush()
    [case] = open_due_cases(session, riyadh_today())
    session.commit()

    one = api_client.get(f"/api/v1/assets/{old.id}", headers=auth(OFFICER))
    assert one.status_code == 200, one.text
    [listed] = api_client.get("/api/v1/assets", params={"branch_code": "RYD-001"},
                              headers=auth(OFFICER)).json()
    assert one.json() == listed and one.json()["open_case_id"] == case.id
    assert api_client.get(f"/api/v1/assets/{old.id}", headers=auth(VIEWER)).status_code == 200

    # outside the caller's branches, missing, or not signed in: never the license
    for who, asset_id in ((OFFICER, theirs.id), (FAR, old.id), (ADMIN, 999_999)):
        r = api_client.get(f"/api/v1/assets/{asset_id}", headers=auth(who))
        assert r.status_code == 404 and r.json() == {"detail": "هذا الترخيص غير موجود"}
    assert api_client.get(f"/api/v1/assets/{old.id}").status_code == 401
    assert api_client.get("/api/v1/assets/0", headers=auth(ADMIN)).status_code == 422

    # an archived version is still readable by id (the license page shows the history)
    old.superseded_at, old.superseded_by_id = utc_now(), theirs.id
    case.state = "closed"
    session.commit()
    archived = api_client.get(f"/api/v1/assets/{old.id}", headers=auth(OFFICER)).json()
    assert archived["superseded_by_id"] == theirs.id and archived["open_case_id"] is None
    coded(api_client.post(f"/api/v1/assets/{old.id}/status", headers=auth(ADMIN),
                          json={"status": "cancelled", "reason": "سبب"}),
          409, "asset_archived")


def test_another_tenants_license_is_not_found(api_client: TestClient, session: Session,
                                              people) -> None:  # noqa: ANN001
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    from app.models import Company
    co = Company(tenant_id="other", name="Other Retail")
    session.add(co)
    session.flush()
    b = Branch(tenant_id="other", company_id=co.id, code="X-1", name="فرع")
    session.add(b)
    session.flush()
    asset = Asset(tenant_id="other", branch_id=b.id, kind="balady", number="X",
                  expiry_date=riyadh_today() + timedelta(days=50))
    session.add(asset)
    session.commit()
    assert api_client.get(f"/api/v1/assets/{asset.id}", headers=auth(ADMIN)).status_code == 404


# --- A lost answer can be asked for again ---------------------------------------------------


def test_confirming_twice_answers_the_saved_result_and_changes_nothing(
        api_client: TestClient, session: Session, people, reads, memory_storage) -> None:  # noqa: ANN001
    branch = session.query(Branch).filter_by(code="RYD-001").one()
    old = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                expiry_date=riyadh_today() + timedelta(days=200))
    session.add(old)
    session.commit()
    draft_id = extract(api_client).json()["draft_id"]
    open_ = api_client.get(f"/api/v1/licenses/drafts/{draft_id}", headers=auth(OFFICER)).json()
    assert open_["confirmed_at"] is None and open_["result"] is None
    assert open_["supersedes"]["asset_id"] == old.id
    first = confirm(api_client, draft_id)
    assert first.status_code == 201 and first.json()["superseded_asset_ids"] == [old.id]
    rows = session.query(intake.AuditLog).count()

    again = confirm(api_client, draft_id)
    assert again.status_code == 200 and again.json() == first.json()
    seen = api_client.get(f"/api/v1/licenses/drafts/{draft_id}", headers=auth(OFFICER))
    assert seen.status_code == 200 and seen.json()["result"] == first.json()
    assert seen.json()["confirmed_at"] is not None and seen.json()["supersedes"] is None
    session.query(LicenseDraft).filter_by(id=draft_id).update(         # long after: still
        {"expires_at": utc_now() - timedelta(days=30)})        # the saved result
    session.commit()
    assert confirm(api_client, draft_id).json() == first.json()
    assert session.query(Asset).count() == 2
    assert session.query(intake.AuditLog).count() == rows              # nothing written

    # somebody else's confirmed draft is still not theirs to see
    for who in (intake.OTHER, VIEWER):
        r = confirm(api_client, draft_id, who=who)
        assert r.status_code in (403, 404) and "asset" not in r.json()
    assert api_client.get(f"/api/v1/licenses/drafts/{draft_id}",
                          headers=auth(intake.OTHER)).status_code == 404
