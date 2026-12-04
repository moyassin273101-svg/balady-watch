"""Regression tests for: duplicate alerts, stale civil-defense cert, missing expiry_date."""
from datetime import timedelta

import pytest
from typer.testing import CliRunner

import cli
from app.models import Alert, License
from app.services.checks import run_checks
from app.services.licenses import ExtractionError, create_from_extraction
from tests.conftest import TODAY


# --- 1) No duplicate alert for the same license + level on the same day ---

def test_same_day_rerun_does_not_duplicate_alerts(session, add_license):
    add_license("commercial_register", 5)
    first = run_checks(session, TODAY)
    second = run_checks(session, TODAY)
    assert len(first) == 1
    assert second == []
    assert session.query(Alert).count() == 1


def test_next_day_creates_new_alert(session, add_license):
    add_license("commercial_register", 5)
    run_checks(session, TODAY)
    again = run_checks(session, TODAY + timedelta(days=1))
    assert len(again) == 1
    assert session.query(Alert).count() == 2


def test_level_change_same_day_creates_new_alert(session, add_license):
    lic = add_license("commercial_register", 8)   # escalate
    run_checks(session, TODAY)
    lic.expiry_date = TODAY + timedelta(days=7)    # now critical
    session.commit()
    again = run_checks(session, TODAY)
    assert [a.level for a in again] == ["critical"]


# --- 2) Latest civil-defense certificate wins (max, not min) ---

def test_renewed_civil_defense_overrides_old_expired_one(add_license):
    add_license("civil_defense", -100)   # old, expired record
    add_license("civil_defense", 300)    # renewed certificate
    lic = add_license("balady", 20)
    from app import rules
    assert rules.check_dependencies(lic) == []


# --- 3) Missing / invalid expiry_date gives a clear Arabic error ---

@pytest.mark.parametrize("bad", [None, "", "not-a-date", "1447-13-40"])
def test_create_from_extraction_rejects_bad_expiry(session, branch, bad):
    with pytest.raises(ExtractionError) as exc:
        create_from_extraction(session, branch, {"type": "balady", "expiry_date": bad})
    assert "تاريخ الانتهاء" in str(exc.value)
    assert session.query(License).count() == 0


def test_create_from_extraction_rejects_bad_issue_date(session, branch):
    with pytest.raises(ExtractionError) as exc:
        create_from_extraction(session, branch, {"expiry_date": "2027-01-01",
                                                 "issue_date": "garbage"})
    assert "تاريخ الإصدار" in str(exc.value)


def test_create_from_extraction_happy_path(session, branch):
    lic = create_from_extraction(session, branch, {"type": "balady", "number": "123",
                                                   "issue_date": "2025-01-01",
                                                   "expiry_date": "2027-01-01"})
    assert lic.id is not None
    assert lic.type == "balady"
    assert str(lic.expiry_date) == "2027-01-01"


def test_cli_add_license_missing_expiry_exits_cleanly(monkeypatch, session_factory, branch,
                                                      tmp_path):
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    monkeypatch.setattr("app.extractor.extract",
                        lambda _path: {"type": "balady", "expiry_date": None})
    cert = tmp_path / "cert.pdf"
    cert.write_bytes(b"%PDF-1.4")
    result = CliRunner().invoke(cli.cli, ["add-license", str(cert), "--branch", "RYD-001"])
    assert result.exit_code == 1
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "تاريخ الانتهاء" in result.output
