"""The master sheet import (docs/features/branches.md): one row per branch with its licenses.
Fake data only (codes TST-..., invented numbers): the repository is public and the owner
imports the real file through the UI."""
import io
from datetime import date, timedelta

from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app import hijri
from app.models import Alert, Asset, AuditLog, Branch, Company, LicenseImport, Region
from app.services.master_sheet import COLUMNS
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now

from .conftest import auth
from .test_branches import CENTRAL, GLOBAL, OFFICER, VIEWER, org  # noqa: F401

FUTURE = riyadh_today() + timedelta(days=400)


def sheet(*rows: dict[str, object], headers: list[str] | None = None) -> bytes:
    """A master sheet: each row is {field: value} over master_sheet.COLUMNS."""
    fields = list(COLUMNS)
    book = Workbook()
    book.active.append(headers or [f"  {COLUMNS[f]}\n" for f in fields])   # spaces trimmed
    for row in rows:
        book.active.append([row.get(f) for f in fields])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def upload(client: TestClient, data: bytes, who: str = GLOBAL) -> Response:
    return client.post("/api/v1/imports/master", headers=auth(who),
                       files={"file": ("master.xlsx", data, "application/octet-stream")})


def commit(client: TestClient, import_id: int, who: str = GLOBAL) -> Response:
    return client.post(f"/api/v1/imports/master/{import_id}/commit", headers=auth(who))


def actions(row: dict) -> dict[str, str | None]:
    return {lic["kind"]: lic["action"] for lic in row["licenses"]}


def test_hijri_dates_are_read_within_a_day() -> None:
    for text, known in (("1446/01/01", date(2024, 7, 7)), ("01/09/1445", date(2024, 3, 11)),
                        ("١٤٤٧/٠١/٠١ هـ", date(2025, 6, 26))):
        assert abs((hijri.parse(text) - known).days) <= 1, text
    assert hijri.parse("not a date") is None and hijri.parse("1446/13/01") is None
    assert hijri.parse("1446/02/30") is None                 # a 29-day month
    assert not hijri.mismatch(date(2024, 7, 7), "1446/01/01")
    assert not hijri.mismatch(date(2024, 7, 7), "")
    assert hijri.mismatch(date(2024, 7, 20), "1446/01/01")


def test_preview_then_commit_writes_branches_and_licenses(
        api_client: TestClient, session: Session, org: dict) -> None:  # noqa: F811
    data = sheet(
        {"code": "TST-010", "name": "فرع جديد", "city": "مدينة د", "region": "central",
         "cr_number": "0000000000", "licensed_area": 250,
         "balady_number": "B-TEST-1", "balady_expiry": FUTURE, "balady_status": "موقوفة",
         "balady_hijri": "1300/01/01", "balady_notes": "ملاحظة تجريبية",
         "cd_number": "CD-TEST-1", "cd_expiry": FUTURE.isoformat(),
         "board_expiry": FUTURE, "cleaning_number": "", "cleaning_expiry": FUTURE,
         "المدة المتبقية للرخصة": "ignored"},
        {"code": "TST-001", "name": "فرع أ", "municipality": "بلدية تجريبية",
         "balady_number": "B-TEST-2", "balady_expiry": "not a date"},
        {"code": "TST-011", "name": "", "balady_number": "B-TEST-3", "balady_expiry": FUTURE},
        {"code": "TST-012", "name": "فرع هـ", "cd_number": "CD-TEST-2",
         "cd_hijri": "1450/01/01"})                                     # Hijri only
    r = upload(api_client, data)
    assert r.status_code == 201, r.text
    preview = r.json()
    assert preview["missing_columns"] == []
    assert preview["notices"] == ["تم تخطي 1 رخصة لأن تاريخها هجري فقط"]
    assert preview["counts"]["licenses_hijri_only"] == 1
    rows = {p["row"]: p for p in preview["rows"]}
    new, old, nameless, hijri_only = rows[2], rows[3], rows[4], rows[5]
    assert hijri_only["licenses"][1]["hijri_only"] and actions(hijri_only)["civil_defense"] == "skip"
    assert (new["valid"], new["branch_action"]) == (True, "create")
    assert actions(new) == {"balady": "new_license", "civil_defense": "new_license",
                            "ad_board_permit": "new_license", "work_permit_24h": "skip",
                            "cleaning_contract": "skip"}
    assert any("الهجري" in w for w in new["warnings"])               # a warning, not an error
    assert new["licenses"][0]["status"] == "suspended"
    assert (old["branch_action"], old["branch_changes"]) == ("update", ["municipality"])
    assert actions(old)["balady"] == "invalid"                        # bad date: only it
    assert not nameless["valid"] and set(actions(nameless).values()) == {None}
    assert session.query(Branch).count() == 2 and session.query(Asset).count() == 0
    assert preview["counts"]["branches_create"] == 2
    done = commit(api_client, preview["import_id"])
    assert done.status_code == 200 and done.json()["counts"] == preview["counts"]
    session.expire_all()
    branch = session.query(Branch).filter_by(code="TST-010").one()
    assert branch.attributes == {"cr_number": "0000000000", "licensed_area": "250"}
    assert branch.region_id == org["central"]
    balady = session.query(Asset).filter_by(branch_id=branch.id, kind="balady").one()
    assert (balady.status, balady.notes, balady.expiry_date) == (
        "suspended", "ملاحظة تجريبية", FUTURE)
    assert session.query(Asset).filter_by(branch_id=branch.id).count() == 3
    alert = session.query(Alert).filter_by(asset_id=balady.id).one()  # as a status change
    assert alert.level == "critical" and balady.status_reason == "ملاحظة تجريبية"
    assert session.get(Branch, org["ryd"]).municipality == "بلدية تجريبية"
    logged = [a.action for a in session.query(AuditLog)]
    assert logged.count("asset.create") == 3 and logged.count("master_sheet.import") == 1
    assert commit(api_client, preview["import_id"]).json() == done.json()   # idempotent


def test_a_newer_license_supersedes_and_the_same_is_unchanged(
        api_client: TestClient, session: Session, org: dict) -> None:  # noqa: F811
    session.add(Asset(tenant_id=T, branch_id=org["ryd"], kind="balady", number="B-OLD",
                      expiry_date=FUTURE - timedelta(days=200), status="active"))
    session.add(Asset(tenant_id=T, branch_id=org["ryd"], kind="civil_defense", number="CD-1",
                      expiry_date=FUTURE, status="suspended"))
    session.commit()
    preview = upload(api_client, sheet(
        {"code": "TST-001", "balady_number": "B-NEW", "balady_expiry": FUTURE,
         "cd_number": "CD-1", "cd_expiry": FUTURE}, {"code": "TST-001"})).json()
    first = preview["rows"][0]
    assert actions(first)["balady"] == "supersede"
    assert actions(first)["civil_defense"] == "unchanged"
    assert any("تختلف عن حالتها" in w for w in first["warnings"])     # sheet: active
    assert "مكرَّر" in preview["rows"][1]["reasons"][0]
    assert commit(api_client, preview["import_id"]).status_code == 200
    session.expire_all()
    old = session.query(Asset).filter_by(number="B-OLD").one()
    assert old.superseded_at is not None


def test_the_import_keeps_the_scope(api_client: TestClient, session: Session,
                                    org: dict) -> None:  # noqa: F811
    rows = upload(api_client, sheet(
        {"code": "TST-002", "name": "اسم آخر"},                         # other region
        {"code": "TST-020", "name": "فرع", "region": "western"},
        {"code": "TST-021", "name": "فرع", "region": "central", "balady_number": "B-9",
         "balady_expiry": FUTURE},
        {"code": "TST-002", "balady_number": "B-8", "balady_expiry": FUTURE}), CENTRAL).json()
    by_row = {p["row"]: p for p in rows["rows"]}
    assert [by_row[n]["valid"] for n in (2, 3, 4, 5)] == [False, False, True, False]
    same = upload(api_client, sheet({"code": "TST-002", "name": "فرع ب"}), CENTRAL).json()
    other = upload(api_client, sheet({"code": "TST-002", "name": "تخمين"}), CENTRAL).json()
    assert same["rows"][0]["reasons"] == other["rows"][0]["reasons"]  # no hint about values
    assert not same["rows"][0]["valid"]
    assert actions(by_row[4])["balady"] == "new_license"
    for who in (OFFICER, VIEWER):
        assert upload(api_client, sheet(), who).status_code == 403
        assert api_client.get("/api/v1/imports/master/template",
                              headers=auth(who)).status_code == 403


def test_the_commit_refuses_a_changed_plan_and_other_imports(
        api_client: TestClient, session: Session, org: dict) -> None:  # noqa: F811
    import_id = upload(api_client, sheet({"code": "TST-031", "name": "فرع"})).json()["import_id"]
    assert commit(api_client, import_id, CENTRAL).status_code == 404     # not theirs
    assert api_client.get(f"/api/v1/imports/{import_id}",                # not a license import
                          headers=auth(GLOBAL)).status_code == 404
    assert api_client.post(f"/api/v1/imports/{import_id}/commit",
                           headers=auth(GLOBAL)).status_code == 404
    session.add(Branch(tenant_id=T, company_id=session.query(Company).first().id,
                       code="TST-031", name="سبقه"))
    session.commit()
    changed = commit(api_client, import_id)
    assert changed.status_code == 409 and changed.json()["code"] == "import_changed"
    expired = upload(api_client, sheet({"code": "TST-032", "name": "فرع"})).json()["import_id"]
    session.query(LicenseImport).filter_by(id=expired).update(
        {"expires_at": utc_now() - timedelta(minutes=1)})
    session.commit()
    assert commit(api_client, expired).json()["code"] == "import_expired"


def test_regions_inactive_branches_and_preview_limits(
        api_client: TestClient, session: Session, org: dict) -> None:  # noqa: F811
    session.add(Region(tenant_id=T, code="north", name="central"))   # a name equal to a code
    session.get(Branch, org["jed"]).is_active = False
    session.commit()
    preview = upload(api_client, sheet(
        {"code": "TST-061", "name": "فرع", "region": "central"},
        {"code": "TST-002", "balady_number": "B-7", "balady_expiry": FUTURE})).json()
    assert preview["rows"][0]["region_code"] == "central"             # the code wins
    assert preview["rows"][1]["licenses"][0]["reasons"] == [
        "هذا الفرع موقوف؛ لا تُضاف له تراخيص جديدة"]
    licenses = api_client.post(
        "/api/v1/imports/licenses", headers=auth(GLOBAL),
        files={"file": ("l.xlsx", sheet(headers=["كود الفرع", "اسم الفرع", "المدينة",
                                                  "نوع الترخيص", "رقم الترخيص",
                                                  "تاريخ الانتهاء"]),
                        "application/octet-stream")})
    assert licenses.status_code == 201, licenses.text
    for _ in range(6):
        upload(api_client, sheet({"code": "TST-062", "name": "فرع"}))
    assert session.get(LicenseImport, licenses.json()["import_id"]) is not None


def test_the_file_is_checked_like_the_license_import(api_client: TestClient,
                                                     org: dict) -> None:  # noqa: F811
    assert upload(api_client, b"not a zip").status_code == 415
    missing = upload(api_client, sheet(headers=["كود مايكروسوفت"]))
    assert missing.status_code == 422 and "الاسم - جديد" in missing.json()["detail"]
    partial = upload(api_client, sheet(headers=["كود مايكروسوفت", "الاسم - جديد"])).json()
    assert "رقم الرخصة" in partial["missing_columns"]
    formula = upload(api_client, sheet({"code": "=1+1", "name": "فرع"})).json()
    assert not formula["rows"][0]["valid"]
    template = api_client.get("/api/v1/imports/master/template", headers=auth(GLOBAL))
    assert template.status_code == 200 and template.content.startswith(b"PK")
    assert upload(api_client, template.content).json()["counts"]["rows"] == 0
