"""License intake hardening: the cleanup of unconfirmed uploads and uncommitted previews,
and the XML parser openpyxl uses. Fake data only."""
from datetime import datetime, timedelta

import openpyxl
import pytest
from sqlalchemy.orm import Session
from typer.testing import CliRunner

import cli
from app.models import (
    DRAFT_TTL,
    Asset,
    AuditLog,
    Branch,
    Document,
    LicenseDraft,
    LicenseImport,
    User,
)
from app.services import audit, import_file, intake_cleanup
from app.services.importer import ImportFileError
from app.services.users import create_user
from app.tenancy import DEFAULT_TENANT_ID as T

NOW = datetime(2026, 12, 14, 9, 0)


@pytest.fixture
def user(session: Session) -> User:
    return create_user(session, T, "uploader@cleanup.test", None, audit.CLI)


def draft(session: Session, store, user: User, branch: Branch, key: str,  # noqa: ANN001
          expired_days: float, confirmed: bool = False) -> LicenseDraft:
    store.put(key, b"%PDF-1.4 fake", "application/pdf")
    expires = NOW - timedelta(days=expired_days)
    row = LicenseDraft(tenant_id=T, created_by=user.id, branch_id=branch.id, s3_key=key,
                       filename="cert.pdf", content_type="application/pdf", size=13,
                       extracted={}, created_at=expires - DRAFT_TTL, expires_at=expires,
                       confirmed_at=expires - timedelta(hours=1) if confirmed else None)
    session.add(row)
    session.flush()
    return row


def preview(session: Session, user: User, expired_days: float,
            committed: bool = False) -> LicenseImport:
    expires = NOW - timedelta(days=expired_days)
    row = LicenseImport(tenant_id=T, created_by=user.id, filename="in.xlsx", size=10,
                        rows=[{"row": 2}], plan=[{"row": 2, "valid": True}],
                        created_at=expires - DRAFT_TTL, expires_at=expires,
                        committed_at=expires - timedelta(hours=1) if committed else None)
    session.add(row)
    session.flush()
    return row


def test_cleanup_removes_only_old_unconfirmed_leftovers(session, branch, user,  # noqa: ANN001
                                                        memory_storage) -> None:  # noqa: ANN001
    old = draft(session, memory_storage, user, branch, "t/old.pdf", 8)
    recent = draft(session, memory_storage, user, branch, "t/recent.pdf", 6)
    confirmed = draft(session, memory_storage, user, branch, "t/confirmed.pdf", 30, True)
    linked = draft(session, memory_storage, user, branch, "t/linked.pdf", 30)
    asset = Asset(tenant_id=T, branch_id=branch.id, kind="signboard", number="S-1",
                  expiry_date=NOW.date() + timedelta(days=300))
    session.add(asset)
    session.flush()
    session.add(Document(tenant_id=T, asset_id=asset.id, kind="license_certificate",
                         s3_key="t/linked.pdf", filename="cert.pdf",
                         content_type="application/pdf", size=13, uploaded_at=NOW))
    stale, fresh, done = preview(session, user, 9), preview(session, user, 1), \
        preview(session, user, 40, committed=True)
    session.commit()
    result = intake_cleanup.cleanup(session, now=NOW, actor=audit.CLI)
    assert result == {"days": 7, "draft_files_deleted": 1, "draft_files_kept": 1,
                      "draft_files_failed": 0, "imports_purged": 1}
    session.expire_all()
    assert set(memory_storage.objects) == {"t/recent.pdf", "t/confirmed.pdf", "t/linked.pdf"}
    assert old.file_deleted_at == NOW and recent.file_deleted_at is None
    assert confirmed.file_deleted_at is None and linked.file_deleted_at is None
    assert (stale.rows, stale.plan, stale.purged_at) == ([], [], NOW)
    assert fresh.rows and fresh.purged_at is None and done.plan and done.purged_at is None
    [row] = session.query(AuditLog).filter_by(action="license_intake.cleanup").all()
    assert (row.actor, row.tenant_id, row.outcome) == ("cli", T, "success")
    assert row.after == result
    again = intake_cleanup.cleanup(session, now=NOW)                    # nothing twice
    assert again["draft_files_deleted"] == 0 and again["imports_purged"] == 0
    assert session.query(LicenseDraft).count() == 4                     # rows are kept


def test_a_file_the_store_refuses_to_delete_is_tried_again(session, branch, user,  # noqa: ANN001
                                                           memory_storage, monkeypatch) -> None:  # noqa: ANN001
    old = draft(session, memory_storage, user, branch, "t/old.pdf", 8)
    session.commit()

    def refuse(key: str) -> None:
        raise OSError("store is down")
    monkeypatch.setattr(memory_storage, "delete", refuse)
    failed = intake_cleanup.cleanup(session, now=NOW)
    assert failed["draft_files_failed"] == 1 and old.file_deleted_at is None
    assert session.query(AuditLog).filter_by(action="license_intake.cleanup").one().outcome \
        == "failed"
    monkeypatch.undo()
    assert intake_cleanup.cleanup(session, now=NOW)["draft_files_deleted"] == 1


def test_the_number_of_days_comes_from_the_environment(monkeypatch) -> None:  # noqa: ANN001
    assert intake_cleanup.cleanup_days() == 7
    for raw, days in (("30", 30), ("1", 1), ("0", 7), ("-1", 7), ("soon", 7), ("9999", 7)):
        monkeypatch.setenv("INTAKE_CLEANUP_DAYS", raw)
        assert intake_cleanup.cleanup_days() == days


def test_the_cli_command_runs_the_cleanup(monkeypatch, session_factory, session, branch,  # noqa: ANN001
                                          user, memory_storage) -> None:  # noqa: ANN001
    import cli_intake
    monkeypatch.setattr(cli_intake, "SessionLocal", session_factory)
    row = LicenseDraft(tenant_id=T, created_by=user.id, branch_id=branch.id, s3_key="t/x.pdf",
                       filename="cert.pdf", content_type="application/pdf", size=1,
                       extracted={}, expires_at=datetime.utcnow() - timedelta(days=30))
    session.add(row)
    session.commit()
    memory_storage.put("t/x.pdf", b"x", "application/pdf")
    result = CliRunner().invoke(cli.cli, ["intake-cleanup"])
    assert result.exit_code == 0, result.output
    assert memory_storage.objects == {}
    session.expire_all()
    assert session.query(AuditLog).filter_by(action="license_intake.cleanup").one().actor == "cli"


def test_openpyxl_parses_with_defusedxml_and_the_reader_refuses_without_it(
        monkeypatch) -> None:  # noqa: ANN001
    import defusedxml  # noqa: F401 - a declared dependency (pyproject.toml)
    from openpyxl.xml import functions
    assert openpyxl.DEFUSEDXML is True
    assert functions.fromstring.__module__.startswith("defusedxml")
    assert openpyxl.LXML is False
    for flag, value in (("DEFUSEDXML", False), ("LXML", True)):
        with monkeypatch.context() as patch:
            patch.setattr(openpyxl, flag, value)
            with pytest.raises(ImportFileError):
                import_file.read_rows(import_file.template_bytes())
    assert import_file.read_rows(import_file.template_bytes()) == []


def test_a_run_never_uses_zero_days(session, branch, user, memory_storage) -> None:  # noqa: ANN001
    just_expired = draft(session, memory_storage, user, branch, "t/now.pdf", 0.01)
    session.commit()
    assert intake_cleanup.cleanup(session, now=NOW, days=0)["days"] == 1
    assert just_expired.file_deleted_at is None and "t/now.pdf" in memory_storage.objects
