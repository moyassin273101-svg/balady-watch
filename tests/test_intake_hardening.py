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
from app.timeutil import utc_now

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
                       extracted={}, expires_at=utc_now() - timedelta(days=30))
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


# --- kind "other": only the document the user picks is replaced -------------------------

OFFICER = "officer@other.test"
PDF = b"%PDF-1.4\n% fake certificate\n"


@pytest.fixture
def other_docs(session: Session, branch: Branch, grant, monkeypatch, memory_storage):  # noqa: ANN001, ANN201
    grant(OFFICER, "branch_officer", "branch", branch.code)
    far = Branch(tenant_id=T, company_id=branch.company_id, code="JED-014", name="فرع التحلية")
    session.add(far)
    session.flush()
    day = NOW.date()
    rows = {name: Asset(tenant_id=T, branch_id=b.id, kind=kind, number=name,
                        expiry_date=day + timedelta(days=200))
            for name, b, kind in (("HEALTH", branch, "other"), ("LEASE", branch, "other"),
                                  ("FAR", far, "other"), ("SIGN", branch, "signboard"))}
    session.add_all(rows.values())
    session.commit()
    monkeypatch.setattr("app.extractor.extract", lambda *a, **k: {
        "type": "other", "number": "NEW-1", "issue_date": None,
        "expiry_date": (day + timedelta(days=600)).isoformat(), "confidence": 0.9,
        "uncertain_fields": []})
    return rows


def save(client, kind: str = "other", number: str = "NEW-1", **fields):  # noqa: ANN001, ANN003, ANN202
    from tests.conftest import auth
    draft_id = client.post(
        "/api/v1/licenses/extract", data={"branch_code": "RYD-001"}, headers=auth(OFFICER),
        files={"file": ("cert.pdf", PDF, "application/octet-stream")}).json()["draft_id"]
    body = {"kind": kind, "number": number,
            "expiry_date": (NOW.date() + timedelta(days=600)).isoformat()} | fields
    return client.post(f"/api/v1/licenses/drafts/{draft_id}/confirm", json=body,
                       headers=auth(OFFICER))


def test_a_new_other_document_archives_nothing(api_client, session, other_docs) -> None:  # noqa: ANN001
    r = save(api_client)
    assert r.status_code == 201, r.text
    assert r.json()["superseded_asset_ids"] == []
    session.expire_all()
    assert session.query(Asset).filter(Asset.superseded_at.isnot(None)).count() == 0


def test_only_the_picked_other_document_is_replaced(api_client, session, other_docs) -> None:  # noqa: ANN001
    health = other_docs["HEALTH"]
    r = save(api_client, supersedes_asset_id=health.id)
    assert r.status_code == 201, r.text
    assert r.json()["superseded_asset_ids"] == [health.id]
    session.expire_all()
    assert session.get(Asset, health.id).superseded_by_id == r.json()["asset"]["id"]
    assert other_docs["LEASE"].superseded_at is None and other_docs["SIGN"].superseded_at is None


def test_the_picked_document_is_validated(api_client, session, other_docs) -> None:  # noqa: ANN001
    health, far, sign = other_docs["HEALTH"], other_docs["FAR"], other_docs["SIGN"]
    assert save(api_client, supersedes_asset_id=far.id).status_code == 404       # other branch
    assert save(api_client, supersedes_asset_id=sign.id).status_code == 404      # other kind
    assert save(api_client, supersedes_asset_id=2147483647).status_code == 404   # missing
    assert save(api_client, supersedes_asset_id=0).status_code == 422
    assert save(api_client, supersedes_asset_id=health.id).status_code == 201
    assert save(api_client, number="NEW-2",
                supersedes_asset_id=health.id).status_code == 404               # archived now
    refused = save(api_client, kind="signboard", number="S-2", supersedes_asset_id=sign.id)
    assert refused.status_code == 422                       # other kinds replace on their own
    session.expire_all()
    assert far.superseded_at is None and sign.superseded_at is None
