"""Excel import of licenses through the API: a preview that writes nothing, then a commit
of the valid rows (all or none). Fake data only."""
import io
import zipfile
from datetime import timedelta

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, Case, LicenseImport
from app.services import import_file
from app.services.case_opening import open_due_cases
from app.services.importer import HEADERS, safe_cell
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now
from tests.conftest import auth

GLOBAL, SCOPED, OTHER, VIEWER = ("global@import.test", "scoped@import.test",
                                 "other@import.test", "viewer@import.test")
DAY = riyadh_today()
LATER = (DAY + timedelta(days=400)).isoformat()


def sheet(*rows: list[object], headers: list[str] | None = None) -> bytes:
    book = Workbook()
    ws = book.active
    ws.append(headers or HEADERS)
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def rezip(data: bytes, change: dict[str, bytes] | None = None,
          add: dict[str, bytes] | None = None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, (change or {}).get(item.filename, src.read(item)))
        for name, content in (add or {}).items():
            dst.writestr(name, content)
    return out.getvalue()


@pytest.fixture
def people(grant, branch: Branch, session: Session) -> Branch:  # noqa: ANN001
    far = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014",
                 name="فرع التحلية")
    session.add(far)
    session.commit()
    grant(GLOBAL, "licensing_manager")
    grant(OTHER, "licensing_manager")
    grant(SCOPED, "licensing_manager", "branch", branch.code)
    grant(VIEWER, "viewer")
    return far


def upload(client, data: bytes, who: str = GLOBAL, name: str = "licenses.xlsx"):  # noqa: ANN001, ANN202
    return client.post("/api/v1/imports/licenses", headers=auth(who),
                       files={"file": (name, data, "application/octet-stream")})


def commit(client, import_id: int, who: str = GLOBAL):  # noqa: ANN001, ANN202
    return client.post(f"/api/v1/imports/{import_id}/commit", headers=auth(who))


def by_row(preview: dict) -> dict[int, dict]:
    return {r["row"]: r for r in preview["rows"]}


def test_preview_says_what_each_row_would_do_and_writes_nothing(
        api_client, session, people) -> None:  # noqa: ANN001
    session.add(Asset(tenant_id=T, branch_id=people.id, kind="balady", number="B-1",
                      expiry_date=DAY + timedelta(days=200)))
    session.add(Asset(tenant_id=T, branch_id=people.id, kind="civil_defense", number="CD-1",
                      expiry_date=DAY + timedelta(days=300)))
    session.commit()
    r = upload(api_client, sheet(
        ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER],                    # 2 new license
        ["JED-014", "", "", "رخصة بلدي", "B-2", LATER],                    # 3 supersede
        ["JED-014", "", "", "دفاع مدني", "CD-1",
         (DAY + timedelta(days=300)).strftime("%d/%m/%Y")],                # 4 unchanged
        ["NEW-1", "فرع جديد", "الدمام", "رخصة بلدي", "B-3", LATER],         # 5 new branch
        ["NEW-1", "", "", "دفاع مدني", "CD-3", LATER],                     # 6 same new branch
        ["NEW-2", "", "", "رخصة بلدي", "B-4", LATER],                      # 7 no name
        ["RYD-001", "", "", "سفينة", "X", LATER],                          # 8 unknown type
        ["RYD-001", "", "", "دفاع مدني", "CD-9", "قريبًا"],                 # 9 bad date
        ["", "", "", "رخصة بلدي", "B-5", LATER],                           # 10 no code
        ["RYD-001", "", "", "رخصة بلدي", "B-10", LATER],                   # 11 duplicate
        ["RYD-001", "", "", "لوحة", "S" * 70, LATER],                      # 12 long number
        ["RYD-001", "", "", "لوحة", "S-1", "1447-01-01"],                  # 13 Hijri year
    ))
    assert r.status_code == 201, r.text
    body = r.json()
    rows = by_row(body)
    assert [(n, rows[n]["action"], rows[n]["new_branch"]) for n in (2, 3, 4, 5, 6)] == [
        (2, "new_license", False), (3, "supersede", False), (4, "unchanged", False),
        (5, "new_license", True), (6, "new_license", False)]
    assert all(not rows[n]["valid"] and rows[n]["action"] is None and rows[n]["reasons"]
               for n in range(7, 14))
    assert "مكرَّر" in rows[11]["reasons"][0] and "NEW-2" in rows[7]["reasons"][0]
    assert body["counts"] == {"rows": 12, "valid": 5, "invalid": 7, "new_branches": 1,
                              "new_licenses": 3, "superseded": 1, "unchanged": 1}
    session.expire_all()
    assert session.query(Asset).count() == 2 and session.query(Branch).count() == 2
    again = api_client.get(f"/api/v1/imports/{body['import_id']}", headers=auth(GLOBAL))
    assert again.json()["rows"] == body["rows"]


def test_commit_writes_the_valid_rows_and_audits_the_import(
        api_client, session, people) -> None:  # noqa: ANN001
    old = Asset(tenant_id=T, branch_id=people.id, kind="balady", number="B-1",
                expiry_date=DAY + timedelta(days=200))
    session.add(old)
    session.commit()
    preview = upload(api_client, sheet(
        ["JED-014", "", "", "رخصة بلدي", "B-2", LATER],
        ["NEW-1", "فرع جديد", "الدمام", "دفاع مدني", "CD-3", LATER],
        ["RYD-001", "", "", "سفينة", "X", LATER])).json()
    r = commit(api_client, preview["import_id"])
    assert r.status_code == 200, r.text
    assert r.json()["counts"] == {"rows": 3, "valid": 2, "invalid": 1, "new_branches": 1,
                                  "new_licenses": 1, "superseded": 1, "unchanged": 0}
    session.expire_all()
    new_branch = session.query(Branch).filter_by(code="NEW-1").one()
    assert (new_branch.tenant_id, new_branch.name, new_branch.city) == (T, "فرع جديد", "الدمام")
    current = session.query(Asset).filter(Asset.superseded_at.is_(None)).order_by(Asset.id).all()
    assert [(a.branch_id, a.kind, a.number, a.tenant_id) for a in current] == [
        (people.id, "balady", "B-2", T), (new_branch.id, "civil_defense", "CD-3", T)]
    assert session.get(Asset, old.id).superseded_by_id == current[0].id      # kept
    rows = session.query(AuditLog).order_by(AuditLog.id).all()
    actions = [a.action for a in rows]
    assert actions.count("asset.import") == 1 and actions.count("asset.create") == 2
    assert actions.count("asset.supersede") == 1 and actions.count("branch.create") == 1
    summary = next(a for a in rows if a.action == "asset.import")
    assert summary.actor == GLOBAL and summary.after["valid"] == 2
    assert summary.entity_id == str(preview["import_id"])
    again = commit(api_client, preview["import_id"])            # written once; asked twice
    assert again.status_code == 200 and again.json()["counts"]["valid"] == 2
    session.expire_all()
    assert [a.action for a in session.query(AuditLog)].count("asset.import") == 1
    assert session.query(Asset).count() == 3


def test_rows_outside_the_callers_scope_are_refused_the_same_way(
        api_client, session, people) -> None:  # noqa: ANN001
    preview = upload(api_client, who=SCOPED, data=sheet(
        ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER],
        ["JED-014", "", "", "رخصة بلدي", "B-2", LATER],                 # exists, out of scope
        ["NOPE-9", "فرع", "", "رخصة بلدي", "B-3", LATER])).json()        # would be new
    rows = by_row(preview)
    assert rows[2]["valid"] and not rows[3]["valid"] and not rows[4]["valid"]
    assert rows[3]["reasons"] == rows[4]["reasons"] == ["الفرع غير موجود أو خارج صلاحيتك"]
    assert commit(api_client, preview["import_id"], SCOPED).json()["counts"]["valid"] == 1
    session.expire_all()
    [only] = session.query(Asset).all()
    assert only.branch.code == "RYD-001" and session.query(Branch).count() == 2


def test_an_import_is_its_uploaders_and_needs_the_permission(
        api_client, session, people, grant) -> None:  # noqa: ANN001
    data = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    assert upload(api_client, data, who=VIEWER).status_code == 403
    assert upload(api_client, data, who="nobody@import.test").status_code == 403
    import_id = upload(api_client, data).json()["import_id"]
    assert commit(api_client, import_id, OTHER).status_code == 404
    assert api_client.get(f"/api/v1/imports/{import_id}",
                          headers=auth(OTHER)).status_code == 404
    assert commit(api_client, import_id, VIEWER).status_code == 403
    assert commit(api_client, 2147483647).status_code == 404
    grant("admin@import.test", "admin")
    assert api_client.get(f"/api/v1/imports/{import_id}",
                          headers=auth("admin@import.test")).status_code == 200
    assert session.query(Asset).count() == 0


def test_commit_refuses_when_the_data_changed_since_the_preview(
        api_client, session, people, branch) -> None:  # noqa: ANN001
    import_id = upload(api_client, sheet(
        ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])).json()["import_id"]
    session.add(Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                      expiry_date=DAY + timedelta(days=100)))        # now it would supersede
    session.commit()
    r = commit(api_client, import_id)
    assert r.status_code == 409 and "المعاينة" in r.json()["detail"]
    session.expire_all()
    assert session.query(Asset).count() == 1
    assert session.get(LicenseImport, import_id).committed_at is None


def test_a_running_case_that_needs_a_decision_makes_the_row_invalid(
        api_client, session, people, branch) -> None:  # noqa: ANN001
    old = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                expiry_date=DAY + timedelta(days=30))
    session.add(old)
    session.flush()
    [case] = open_due_cases(session, DAY)
    session.commit()
    same_day = (DAY + timedelta(days=30)).isoformat()
    asks = upload(api_client, sheet(["RYD-001", "", "", "رخصة بلدي", "B-2", same_day])).json()
    assert not asks["rows"][0]["valid"] and "حالة تجديد" in asks["rows"][0]["reasons"][0]
    closes = upload(api_client, sheet(["RYD-001", "", "", "رخصة بلدي", "B-2", LATER])).json()
    assert closes["rows"][0]["action"] == "supersede"
    assert commit(api_client, closes["import_id"]).status_code == 200
    session.expire_all()
    assert session.get(Case, case.id).state == "closed"


def test_a_failure_in_the_middle_writes_nothing(api_client, session, people,  # noqa: ANN001
                                                monkeypatch) -> None:  # noqa: ANN001
    from app.services import supersede
    import_id = upload(api_client, sheet(
        ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER],
        ["NEW-1", "فرع جديد", "", "رخصة بلدي", "B-3", LATER])).json()["import_id"]
    calls = {"n": 0}
    real = supersede.supersede

    def second_fails(*args: object, **kwargs: object) -> list:
        calls["n"] += 1
        if calls["n"] == 2:
            raise supersede.SupersedeError("يعمل الروبوت الآن")
        return real(*args, **kwargs)
    monkeypatch.setattr("app.services.supersede.supersede", second_fails)
    assert commit(api_client, import_id).status_code == 409
    session.expire_all()
    assert session.query(Asset).count() == 0 and session.query(Branch).count() == 2


@pytest.mark.parametrize(("build", "status", "word"), [
    (lambda ok: b"%PDF-1.4 not a workbook", 415, "xlsx"),
    (lambda ok: b"PK\x03\x04 broken zip", 415, "xlsx"),
    (lambda ok: b"", 400, "فارغ"),
    (lambda ok: rezip(ok, add={"xl/vbaProject.bin": b"macro"}), 422, "الماكرو"),
    (lambda ok: rezip(ok, change={"[Content_Types].xml": b"<Types>macroEnabled</Types>"}),
     422, "الماكرو"),
    (lambda ok: rezip(ok, add={"xl/evil.xml": b"<!DOCTYPE x [<!ENTITY a 'b'>]><x/>"}),
     422, "XML"),
    (lambda ok: sheet(headers=["كود الفرع", "اسم الفرع"]), 422, "أعمدة ناقصة"),
])
def test_unusable_files_are_refused(api_client, session, people, build, status, word) -> None:  # noqa: ANN001
    ok = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    r = upload(api_client, build(ok), name="licenses.xlsx")
    assert r.status_code == status and word in r.json()["detail"], r.text
    assert session.query(LicenseImport).count() == 0


def test_limits_on_size_rows_and_cells(api_client, people, monkeypatch) -> None:  # noqa: ANN001
    row = ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER]
    monkeypatch.setattr(import_file, "MAX_ROWS", 2)
    many = upload(api_client, sheet(row, row, row))
    assert many.status_code == 422 and "أكثر من 2" in many.json()["detail"]
    long = upload(api_client, sheet(["RYD-001", "ن" * 300, "", "رخصة بلدي", "B-9", LATER]))
    assert not long.json()["rows"][0]["valid"]
    monkeypatch.setattr(import_file, "MAX_BYTES", 100)
    assert upload(api_client, sheet(row)).status_code == 413


def test_formulas_are_never_evaluated_or_trusted(api_client, session, people) -> None:  # noqa: ANN001
    preview = upload(api_client, sheet(
        ["RYD-001", "", "", "رخصة بلدي", "=1+1", LATER],
        ["RYD-001", "", "", "دفاع مدني", "CD-1", "=TODAY()+400"],
        ['=HYPERLINK("http://example.invalid","RYD-001")', "", "", "لوحة", "S-1", LATER],
    )).json()
    assert [r["valid"] for r in preview["rows"]] == [False, False, False]
    assert all("معادلة" in " ".join(r["reasons"]) for r in preview["rows"])
    assert commit(api_client, preview["import_id"]).json()["counts"]["valid"] == 0
    assert session.query(Asset).count() == 0


def test_the_template_is_served_and_written_cells_are_formula_safe(
        api_client, people, tmp_path) -> None:  # noqa: ANN001
    r = api_client.get("/api/v1/imports/licenses/template", headers=auth(GLOBAL))
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    book = load_workbook(io.BytesIO(r.content))
    assert [c.value for c in book.active[1]] == HEADERS
    assert upload(api_client, r.content).json()["counts"]["rows"] == 0     # round trip
    assert api_client.get("/api/v1/imports/licenses/template",
                          headers=auth(VIEWER)).status_code == 403
    assert [safe_cell(v) for v in ("=1+1", "+1", "-1", "@x", "RYD-001", 5, None)] == [
        "'=1+1", "'+1", "'-1", "'@x", "RYD-001", 5, None]
    from app.services.importer import write_template
    out = write_template(tmp_path / "t.xlsx", [["=cmd|' /C calc'!A0", "x", "", "", "", ""]])
    assert load_workbook(out).active["A2"].value == "'=cmd|' /C calc'!A0"


def test_the_import_upload_has_its_own_rate_limit(api_client, people, monkeypatch) -> None:  # noqa: ANN001
    from api.ratelimit import category, settings
    assert category("POST", "/api/v1/imports/licenses") == "imports"
    assert category("POST", "/api/v1/imports/7/commit") == "write"
    monkeypatch.setenv("RATE_LIMIT_IMPORT", "1/minute")
    settings.cache_clear()
    data = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    assert upload(api_client, data).status_code == 201
    limited = upload(api_client, data)
    assert limited.status_code == 429 and "Retry-After" in limited.headers


def sheet_xml(data: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("xl/worksheets/sheet1.xml")


def test_a_sheet_that_claims_billions_of_rows_is_refused_quickly(api_client, people) -> None:  # noqa: ANN001
    import re
    import time
    ok = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    xml = sheet_xml(ok)
    far_row = xml.replace(b'<row r="2"', b'<row r="99999999999"')
    far_row = re.sub(rb'r="([A-F])2"', rb'r="\g<1>99999999999"', far_row)
    huge_dimension = re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:F99999999999"', xml)
    no_dimension = re.sub(rb'<dimension ref="[^"]*"\s*/>', b"", far_row)
    for bad in (far_row, huge_dimension, no_dimension):
        started = time.monotonic()
        r = upload(api_client, rezip(ok, change={"xl/worksheets/sheet1.xml": bad}))
        assert time.monotonic() - started < 10, "the reader must not walk the claimed rows"
        assert r.status_code in (201, 422), r.text
        if r.status_code == 201:                      # only the real rows were read
            assert r.json()["counts"]["rows"] <= 1


def test_blank_rows_count_against_a_budget(api_client, people, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(import_file, "SCAN_ROWS", 20)
    blanks = [[None] * 6 for _ in range(40)]
    r = upload(api_client, sheet(*blanks, ["RYD-001", "", "", "رخصة بلدي", "B-9", LATER]))
    assert r.status_code == 422 and "الصفوف الفارغة" in r.json()["detail"]


@pytest.mark.parametrize("part", [
    {"xl/worksheets/extra.dat": b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><x/>"},
    {"xl/extra.xml": "<?xml version='1.0' encoding='UTF-16'?><x/>".encode("utf-16")},
    {"xl/extra.xml": b"<?xml version='1.0' encoding='cp037'?><x/>"},
    {"xl/extra.bin": b"\xef\xbb\xbf  <!DOCTYPE x><x/>"},
])
def test_xml_tricks_in_any_part_are_refused(api_client, session, people, part) -> None:  # noqa: ANN001
    ok = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    r = upload(api_client, rezip(ok, add=part))
    assert r.status_code == 422 and "XML" in r.json()["detail"]
    assert session.query(LicenseImport).count() == 0


def test_the_archive_budget(api_client, people, monkeypatch) -> None:  # noqa: ANN001
    ok = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    assert upload(api_client, rezip(ok, add={"xl/media/picture.png": b"\x89PNG" + b"0" * 64})
                  ).status_code == 201                        # a harmless binary part is fine
    monkeypatch.setattr(import_file, "MAX_PART", 1024)
    big = upload(api_client, rezip(ok, add={"xl/big.bin": b"0" * 2048}))
    assert big.status_code == 422 and "أكبر من المسموح" in big.json()["detail"]
    monkeypatch.setattr(import_file, "MAX_MEMBERS", 3)
    assert upload(api_client, ok).status_code == 422


def test_array_formulas_are_refused_too(api_client, people) -> None:  # noqa: ANN001
    from openpyxl.worksheet.formula import ArrayFormula
    book = Workbook()
    ws = book.active
    ws.append(HEADERS)
    ws.append(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    ws["B2"] = ArrayFormula("B2", "=SUM(1,2)")
    out = io.BytesIO()
    book.save(out)
    [row] = upload(api_client, out.getvalue()).json()["rows"]
    assert not row["valid"] and "معادلة" in row["reasons"][0]
    assert "object at" not in str(row)


def test_previews_do_not_pile_up_and_cells_go_after_the_commit(
        api_client, session, people, monkeypatch) -> None:  # noqa: ANN001

    from app.services import import_plan
    data = sheet(["RYD-001", "", "", "رخصة بلدي", "B-9", LATER])
    ids = [upload(api_client, data).json()["import_id"] for _ in range(7)]
    session.expire_all()
    kept = [i for (i,) in session.query(LicenseImport.id).order_by(LicenseImport.id)]
    assert kept == ids[-import_plan.OPEN_PREVIEWS:]             # the caller's newest five
    assert commit(api_client, ids[0]).status_code == 404        # removed
    assert commit(api_client, ids[-1]).status_code == 200
    session.expire_all()
    done = session.get(LicenseImport, ids[-1])
    assert done.rows == [] and done.result["valid"] == 1        # committed: kept, no cells
    session.query(LicenseImport).filter(LicenseImport.id == ids[-2]).update(
        {"expires_at": utc_now() - timedelta(minutes=1)})
    session.commit()
    upload(api_client, data, who=OTHER)                         # anyone's upload purges
    session.expire_all()
    assert session.get(LicenseImport, ids[-2]) is None
    assert session.get(LicenseImport, ids[-1]) is not None
