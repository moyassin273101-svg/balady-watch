"""Tests for Excel import (service + CLI)."""
from datetime import date, datetime

import pytest
from openpyxl import Workbook
from typer.testing import CliRunner

import cli
from app.models import Branch, Company, License
from app.services.import_cli import import_excel
from app.services.importer import HEADERS, ImportFileError, write_template
from app.timeutil import riyadh_today

SAMPLE = "samples/licenses_sample.xlsx"


def test_imports_new_branches_and_licenses(session, tmp_path):
    path = write_template(tmp_path / "in.xlsx", [
        ["RYD-100", "فرع الملقا", "الرياض", "بلدي", "B-1", "2027-03-01"],
        ["RYD-100", "فرع الملقا", "الرياض", "دفاع مدني", "CD-1", datetime(2027, 5, 1)],
        ["JED-200", "فرع السلامة", "جدة", "commercial_register", 700123, "15/08/2027"],
    ])
    r = import_excel(session, path)
    assert (r.branches_created, r.licenses_created, r.licenses_superseded) == (2, 3, 0)
    assert r.errors == []
    lics = {(l.branch.code, l.type): l for l in session.query(License).all()}
    assert lics[("RYD-100", "balady")].expiry_date == date(2027, 3, 1)
    assert lics[("RYD-100", "civil_defense")].expiry_date == date(2027, 5, 1)
    cr = lics[("JED-200", "commercial_register")]
    assert cr.expiry_date == date(2027, 8, 15)
    assert cr.number == "700123"
    assert session.query(Company).one().name == "Demo Retail"


def test_reimport_creates_a_new_version_and_never_overwrites_the_expiry(session, tmp_path):
    p1 = write_template(tmp_path / "a.xlsx", [["RYD-100", "فرع الملقا", "الرياض", "بلدي", "B-1", "2027-03-01"]])
    p2 = write_template(tmp_path / "b.xlsx", [["RYD-100", "", "", "بلدي", "B-2", "2028-03-01"]])
    import_excel(session, p1)
    r = import_excel(session, p2)
    assert (r.branches_created, r.licenses_created, r.licenses_superseded) == (0, 1, 1)
    old, new = session.query(License).order_by(License.id).all()
    assert old.expiry_date == date(2027, 3, 1) and old.number == "B-1"      # kept as it was
    assert old.superseded_by_id == new.id and old.superseded_at is not None
    assert new.expiry_date == date(2028, 3, 1) and new.superseded_at is None
    assert new.branch.name == "فرع الملقا"
    same = import_excel(session, p2)                                        # nothing to do
    assert (same.licenses_created, same.unchanged) == (0, 1)
    assert session.query(License).count() == 2


def test_the_cli_import_applies_the_same_rules_as_the_api(session, branch, tmp_path):
    from datetime import timedelta

    from app.models import Asset, Case
    from app.services.case_opening import open_due_cases
    day = riyadh_today()
    session.add(Asset(tenant_id=branch.tenant_id, branch_id=branch.id, kind="balady",
                      number="B-1", expiry_date=day + timedelta(days=30)))
    session.flush()
    [case] = open_due_cases(session, day)
    session.commit()
    later = (day + timedelta(days=400)).isoformat()
    path = write_template(tmp_path / "in.xlsx", [
        ["RYD-001", "", "", "بلدي", "B-2", (day + timedelta(days=30)).isoformat()],  # asks
        ["RYD-001", "", "", "دفاع مدني", "CD-1", "1447-01-01"],                      # year
    ])
    r = import_excel(session, path)
    assert r.licenses_created == 0 and [e.row for e in r.errors] == [2, 3]
    assert "حالة تجديد" in r.errors[0].message
    ok = write_template(tmp_path / "ok.xlsx", [["RYD-001", "", "", "بلدي", "B-2", later]])
    assert import_excel(session, ok).licenses_superseded == 1
    assert session.get(Case, case.id).state == "closed"                  # renewed
    assert session.query(Asset).filter(Asset.superseded_at.is_(None)).count() == 1


def test_existing_branch_is_reused(session, branch, tmp_path):
    path = write_template(tmp_path / "in.xlsx", [["RYD-001", "", "", "لوحة", "S-9", "2027-01-01"]])
    r = import_excel(session, path)
    assert r.branches_created == 0
    assert session.query(Branch).count() == 1
    assert session.query(License).one().branch_id == branch.id


def test_bad_rows_are_reported_and_skipped(session, tmp_path):
    path = write_template(tmp_path / "in.xlsx", [
        ["", "بدون كود", "الرياض", "بلدي", "X", "2027-01-01"],
        ["RYD-1", "فرع", "الرياض", "رخصة غريبة", "X", "2027-01-01"],
        ["RYD-1", "فرع", "الرياض", "بلدي", "X", "بكرة"],
        ["RYD-1", "فرع", "الرياض", "بلدي", "X", None],
        ["NEW-1", "", "الرياض", "بلدي", "X", "2027-01-01"],
        [None, None, None, None, None, None],
        ["RYD-1", "فرع", "الرياض", "بلدي", "OK", "2027-01-01"],
    ])
    r = import_excel(session, path)
    assert [e.row for e in r.errors] == [2, 3, 4, 5, 6]
    assert "كود الفرع" in r.errors[0].message
    assert "رخصة غريبة" in r.errors[1].message
    assert "تاريخ الانتهاء" in r.errors[2].message
    assert "اسم الفرع مطلوب" in r.errors[4].message
    assert r.licenses_created == 1
    assert session.query(License).one().number == "OK"


def test_missing_columns_raise(session, tmp_path):
    wb = Workbook()
    wb.active.append(["كود الفرع", "المدينة"])
    path = tmp_path / "bad.xlsx"
    wb.save(path)
    with pytest.raises(ImportFileError) as exc:
        import_excel(session, path)
    assert "نوع الترخيص" in str(exc.value)


def test_non_excel_file_raises(session, tmp_path):
    path = tmp_path / "x.xlsx"
    path.write_text("not excel")
    with pytest.raises(ImportFileError):
        import_excel(session, path)


def test_sample_file_imports_cleanly(session):
    r = import_excel(session, SAMPLE)
    assert r.errors == []
    assert r.licenses_created >= 5


def test_template_has_expected_headers(tmp_path):
    from openpyxl import load_workbook
    ws = load_workbook(write_template(tmp_path / "t.xlsx")).active
    assert [c.value for c in ws[1]] == HEADERS


def test_cli_import(monkeypatch, session_factory, session, tmp_path):
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    monkeypatch.setattr(cli, "init_db", lambda: None)
    path = write_template(tmp_path / "in.xlsx", [
        ["RYD-100", "فرع الملقا", "الرياض", "بلدي", "B-1", "2027-03-01"],
        ["RYD-100", "فرع الملقا", "الرياض", "؟", "B-2", "2027-03-01"],
    ])
    result = CliRunner().invoke(cli.cli, ["import", str(path)])
    assert result.exit_code == 2  # imported, but with row errors
    assert "تراخيص جديدة: 1" in result.output
    assert "صف 3" in result.output
    assert session.query(License).count() == 1


def test_cli_import_bad_file(monkeypatch, session_factory, tmp_path):
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    monkeypatch.setattr(cli, "init_db", lambda: None)
    bad = tmp_path / "x.xlsx"
    bad.write_text("nope")
    result = CliRunner().invoke(cli.cli, ["import", str(bad)])
    assert result.exit_code == 1
    assert "xlsx" in result.output
