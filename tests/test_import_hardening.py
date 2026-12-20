"""The master sheet commit and the branch PATCH decide on the data as it is under the locks
(CodeRabbit on #99): a stale preview is refused with 409 import_changed, a region grant is
checked on the branch's region as it is now, a duplicate code is 409 and a name of spaces
is 422. Fake data only: the repository is public."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models import Asset, AuditLog, Branch, User
from app.services import branches, master_import
from app.services.access import Principal, load_principal, rescoped
from app.services.import_plan import LicenseImportError
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .conftest import auth
from .test_branches import CENTRAL, GLOBAL, ONE, org, patch, post  # noqa: F401
from .test_master_import import FUTURE, commit, sheet, upload


def principal_of(session_factory: sessionmaker, email: str) -> Principal:
    with session_factory() as s:
        return load_principal(s, s.query(User).filter_by(email=email).one())


def change_branch(session_factory: sessionmaker, branch_id: int, **values: object) -> None:
    """Another request changes the branch and commits."""
    with session_factory() as s:
        branch = s.get(Branch, branch_id)
        for key, value in values.items():
            setattr(branch, key, value)
        s.commit()


def imported(session_factory: sessionmaker) -> int:
    with session_factory() as s:
        return s.query(AuditLog).filter_by(action="master_sheet.import").count()


def test_a_value_changed_since_the_preview_refuses_the_commit(
        api_client: TestClient, session_factory: sessionmaker, org: dict) -> None:  # noqa: F811
    preview = upload(api_client, sheet({"code": "TST-001", "city": "مدينة جديدة"})).json()
    assert preview["rows"][0]["branch_changes"] == ["city"]
    change_branch(session_factory, org["ryd"], city="مدينة أخرى")
    refused = commit(api_client, preview["import_id"])
    assert refused.status_code == 409 and refused.json()["code"] == "import_changed"
    with session_factory() as s:
        assert s.get(Branch, org["ryd"]).city == "مدينة أخرى"            # not overwritten
    assert imported(session_factory) == 0


def test_a_field_outside_the_plan_may_change(
        api_client: TestClient, session_factory: sessionmaker, org: dict) -> None:  # noqa: F811
    preview = upload(api_client, sheet({"code": "TST-001", "municipality": "بلدية د",
                                        "cr_number": "0000000001"})).json()
    assert preview["rows"][0]["branch_changes"] == ["attributes", "municipality"]
    change_branch(session_factory, org["ryd"], city="مدينة أخرى",
                  attributes={"signboard_size": "2x1"})                # not in the sheet
    assert commit(api_client, preview["import_id"]).status_code == 200
    with session_factory() as s:
        branch = s.get(Branch, org["ryd"])
        assert (branch.city, branch.municipality) == ("مدينة أخرى", "بلدية د")
        assert branch.attributes == {"signboard_size": "2x1", "cr_number": "0000000001"}


def test_a_license_replaced_since_the_preview_refuses_the_commit(
        api_client: TestClient, session: Session, session_factory: sessionmaker,
        org: dict) -> None:  # noqa: F811
    a = Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-A",
              expiry_date=FUTURE - timedelta(days=300), status="active")
    session.add(a)
    session.commit()
    preview = upload(api_client, sheet({"code": "TST-001", "balady_number": "B-C",
                                        "balady_expiry": FUTURE})).json()
    assert preview["rows"][0]["licenses"][0]["action"] == "supersede"
    with session_factory() as s:                      # meanwhile A is replaced by B
        b = Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-B",
                  expiry_date=FUTURE - timedelta(days=100), status="active")
        s.add(b)
        s.flush()
        old = s.get(Asset, a.id)
        old.superseded_by_id, old.superseded_at = b.id, utc_now()
        s.commit()
        b_id = b.id
    refused = commit(api_client, preview["import_id"])
    assert refused.status_code == 409 and refused.json()["code"] == "import_changed"
    with session_factory() as s:
        assert s.get(Asset, b_id).superseded_at is None                  # B stays current
        assert s.query(Asset).filter_by(number="B-C").count() == 0


def test_a_branch_moved_out_of_the_region_is_refused_under_the_lock(
        api_client: TestClient, session_factory: sessionmaker, org: dict) -> None:  # noqa: F811
    preview = upload(api_client, sheet({"code": "TST-001", "municipality": "بلدية د"}),
                     CENTRAL).json()
    assert preview["rows"][0]["valid"]
    stale = principal_of(session_factory, CENTRAL)            # loaded when the request began
    assert stale.can("branches", "manage", org["ryd"])
    change_branch(session_factory, org["ryd"], region_id=org["western"])
    with session_factory() as s, pytest.raises(LicenseImportError) as refused:
        master_import.commit(s, stale, preview["import_id"])
    assert (refused.value.status, refused.value.code) == (409, "import_changed")
    with session_factory() as s, pytest.raises(branches.BranchError) as hidden:
        branches.update(s, stale, org["ryd"], {"name": "اسم آخر"})
    assert hidden.value.status == 404
    with session_factory() as s:
        branch = s.get(Branch, org["ryd"])
        assert (branch.name, branch.municipality) == ("فرع أ", None)    # nothing written
    assert imported(session_factory) == 0


def test_branch_and_global_grants_are_not_changed_by_the_recheck(
        session_factory: sessionmaker, org: dict) -> None:  # noqa: F811
    one, everyone = principal_of(session_factory, ONE), principal_of(session_factory, GLOBAL)
    change_branch(session_factory, org["ryd"], region_id=org["western"])
    with session_factory() as s:
        assert rescoped(s, one) == one and rescoped(s, everyone) == everyone
        branches.update(s, one, org["ryd"], {"city": "مدينة ب"})        # its own branch
    with session_factory() as s:
        branches.update(s, everyone, org["jed"], {"city": "مدينة ج"})
        central = rescoped(s, principal_of(session_factory, CENTRAL))
        assert not central.can("branches", "manage", org["ryd"])
        assert central.can_in_region("branches", "manage", org["central"])


def test_a_code_saved_meanwhile_is_409_not_500(
        api_client: TestClient, session_factory: sessionmaker, org: dict,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    first = branches.default_company

    def racing(session: Session, tid: str):  # noqa: ANN202 - the other request wins
        company = first(session, tid)
        with session_factory() as s:
            s.add(Branch(tenant_id=T, company_id=company.id, code="TST-050", name="سبقه"))
            s.commit()
        return company

    monkeypatch.setattr(branches, "default_company", racing)
    r = post(api_client, GLOBAL, code="TST-050", name="فرع")
    assert r.status_code == 409 and r.json()["code"] == "branch_code_taken"
    with session_factory() as s:
        assert s.query(Branch).filter_by(code="TST-050").one().name == "سبقه"


def test_a_name_of_spaces_is_refused(api_client: TestClient, org: dict) -> None:  # noqa: F811
    assert post(api_client, GLOBAL, code="TST-060", name="   ").status_code == 422
    assert patch(api_client, org["ryd"], GLOBAL, name="   ").status_code == 422
    assert patch(api_client, org["ryd"], GLOBAL, city="مدينة ب").status_code == 200
    assert api_client.get(f"/api/v1/branches/{org['ryd']}",
                          headers=auth(GLOBAL)).json()["name"] == "فرع أ"


def test_a_code_saved_meanwhile_during_the_import_is_import_changed(
        api_client: TestClient, session_factory: sessionmaker, org: dict,  # noqa: F811
        monkeypatch: pytest.MonkeyPatch) -> None:
    preview = upload(api_client, sheet({"code": "TST-070", "name": "فرع"})).json()
    first = branches.default_company

    def racing(session: Session, tid: str):  # noqa: ANN202 - the other request wins
        company = first(session, tid)
        with session_factory() as s:
            s.add(Branch(tenant_id=T, company_id=company.id, code="TST-070", name="سبقه"))
            s.commit()
        return company

    monkeypatch.setattr(branches, "default_company", racing)
    refused = commit(api_client, preview["import_id"])
    assert refused.status_code == 409 and refused.json()["code"] == "import_changed"
    assert imported(session_factory) == 0
