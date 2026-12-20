"""License intake: the reviewed certificate upload (extract -> confirm), drafts and their
owners, and what the old one-step upload does now. Fake data only; the extractor and S3
are replaced (no network)."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, Document, LicenseDraft, Tenant
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now
from tests.conftest import auth

OFFICER, OTHER, ADMIN, VIEWER = ("officer@intake.test", "other@intake.test",
                                 "admin@intake.test", "viewer@intake.test")
PDF = b"%PDF-1.4 fake certificate"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
SOON = riyadh_today() + timedelta(days=400)


@pytest.fixture
def people(grant, branch: Branch) -> None:  # noqa: ANN001
    grant(OFFICER, "branch_officer", "branch", branch.code)
    grant(OTHER, "branch_officer", "branch", branch.code)
    grant(ADMIN, "admin")
    grant(VIEWER, "viewer")


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> dict:
    """The extractor's answer for the test; change it in place."""
    answer = {"type": "balady", "number": "B-100", "issue_date": "2026-01-01",
              "expiry_date": SOON.isoformat(), "confidence": 0.95, "uncertain_fields": []}
    seen: dict = {"answer": answer, "calls": []}

    def fake(file_path: str = "upload", data: bytes | None = None, mime: str = "") -> dict:
        seen["calls"].append((file_path, mime))
        return dict(seen["answer"])
    monkeypatch.setattr("app.extractor.extract", fake)
    return seen


def extract(client, who: str = OFFICER, content: bytes = PDF, name: str = "cert.pdf",  # noqa: ANN001
            branch: str = "RYD-001", kind: str | None = None):  # noqa: ANN202
    data = {"branch_code": branch} | ({"kind": kind} if kind else {})
    return client.post("/api/v1/licenses/extract", data=data, headers=auth(who),
                       files={"file": (name, content, "application/octet-stream")})


def confirm(client, draft_id: int, who: str = OFFICER, **fields):  # noqa: ANN001, ANN003, ANN202
    body = {"kind": "balady", "number": "B-100", "expiry_date": SOON.isoformat()} | fields
    return client.post(f"/api/v1/licenses/drafts/{draft_id}/confirm", json=body,
                       headers=auth(who))


def actions(session: Session) -> list[str]:
    session.expire_all()
    return [row.action for row in session.query(AuditLog).order_by(AuditLog.id)]


def test_extract_stores_the_file_and_creates_no_license(
        api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    r = extract(api_client, name="../../رخصة فرع العليا.pdf")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extracted"] == {"kind": "balady", "number": "B-100",
                                 "issue_date": "2026-01-01",
                                 "expiry_date": SOON.isoformat(), "uncertain_fields": []}
    assert body["supersedes"] is None and body["branch_code"] == "RYD-001"
    assert session.query(Asset).count() == 0
    [key] = memory_storage.objects
    assert key.startswith(f"{T}/license-intake/") and key.endswith(".pdf")
    assert "رخصة" not in key and ".." not in key and len(key.split("/")[-1]) >= 32
    assert reads["calls"] == [("upload", "application/pdf")]      # content type by sniffing
    assert "license_draft.create" in actions(session)
    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    created = datetime.fromisoformat(body["created_at"].replace("Z", "+00:00"))
    assert expires - created == timedelta(hours=24)


@pytest.mark.parametrize(("content", "name", "status"), [
    (b"MZ\x90\x00 not a certificate", "cert.pdf", 415),      # the extension is not trusted
    (b"", "cert.pdf", 400),
    (b"PK\x03\x04 a zip", "cert.png", 415),
])
def test_extract_checks_the_content_not_the_name(
        api_client, session, people, reads, memory_storage, content, name, status) -> None:  # noqa: ANN001
    assert extract(api_client, content=content, name=name).status_code == status
    assert memory_storage.objects == {} and session.query(LicenseDraft).count() == 0
    assert reads["calls"] == []


def test_a_png_named_pdf_is_a_png(api_client, people, reads, memory_storage) -> None:  # noqa: ANN001
    assert extract(api_client, content=PNG, name="cert.pdf").json()["content_type"] == \
        "image/png"


def test_extract_refuses_a_file_over_the_limit(
        api_client, people, reads, memory_storage, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr("app.services.intake.MAX_BYTES", 16)
    assert extract(api_client).status_code == 413
    assert memory_storage.objects == {}


def test_extract_scope_and_role(api_client, session, people, reads, memory_storage,  # noqa: ANN001
                                branch) -> None:  # noqa: ANN001
    session.add(Branch(tenant_id=T, company_id=branch.company_id, code="JED-014",
                       name="فرع التحلية"))
    session.commit()
    assert extract(api_client, branch="JED-014").status_code == 404     # out of scope
    assert extract(api_client, branch="NOPE").status_code == 404
    assert extract(api_client, who=VIEWER).status_code == 403
    assert extract(api_client, kind="not-a-kind").status_code == 422
    assert memory_storage.objects == {}


def test_a_failed_reading_keeps_nothing(api_client, session, people, memory_storage,  # noqa: ANN001
                                        monkeypatch) -> None:  # noqa: ANN001
    def boom(**_: object) -> dict:
        raise RuntimeError("provider exploded with details")
    monkeypatch.setattr("app.extractor.extract", boom)
    r = extract(api_client)
    assert r.status_code == 502 and "exploded" not in r.text
    assert memory_storage.objects == {} and session.query(LicenseDraft).count() == 0


def test_unreadable_values_become_null_and_uncertain(api_client, people, reads,  # noqa: ANN001
                                                     memory_storage) -> None:  # noqa: ANN001
    reads["answer"] = {"type": "spaceship", "number": "N" * 200, "issue_date": "1447/01/01",
                       "expiry_date": "soon", "confidence": 0.95}
    got = extract(api_client).json()["extracted"]
    assert got["kind"] == "other" and len(got["number"]) == 64
    assert got["issue_date"] is None and got["expiry_date"] is None
    assert got["uncertain_fields"] == ["expiry_date", "issue_date", "kind"]
    chosen = extract(api_client, kind="civil_defense").json()["extracted"]
    assert chosen["kind"] == "civil_defense" and "kind" not in chosen["uncertain_fields"]


def test_confirm_creates_the_license_and_links_the_file(
        api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    draft = extract(api_client).json()
    r = confirm(api_client, draft["draft_id"], number=" B-200 ", issue_date="2026-02-01")
    assert r.status_code == 201, r.text
    body = r.json()
    asset = session.query(Asset).one()
    assert (asset.kind, asset.number, asset.status, asset.tenant_id) == (
        "balady", "B-200", "active", T)                       # the user's value, trimmed
    assert body["asset"]["id"] == asset.id and body["superseded_asset_ids"] == []
    doc = session.query(Document).one()
    assert (doc.asset_id, doc.case_id, doc.kind) == (asset.id, None, "license_certificate")
    assert doc.s3_key in memory_storage.objects and body["document_id"] == doc.id
    assert actions(session)[-1] == "asset.create"
    again = confirm(api_client, draft["draft_id"], number="B-999")       # already confirmed:
    assert again.status_code == 200 and again.json() == body            # the saved result
    assert session.query(Asset).count() == 1 and actions(session).count("asset.create") == 1


@pytest.mark.parametrize("fields", [
    {"kind": "spaceship"},
    {"issue_date": (SOON + timedelta(days=1)).isoformat()},      # issued after it expires
    {"expiry_date": "1447-01-01"},                               # a Hijri year
    {"expiry_date": "not a date"},
    {"number": "N" * 65},
    {"branch_code": "JED-014"},                                  # unknown field
    {"case_action": "delete"},
])
def test_confirm_validates_the_reviewed_fields(api_client, session, people, reads,  # noqa: ANN001
                                               memory_storage, fields) -> None:  # noqa: ANN001
    draft = extract(api_client).json()
    assert confirm(api_client, draft["draft_id"], **fields).status_code == 422
    assert session.query(Asset).count() == 0


def test_a_draft_is_its_owners(api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    draft_id = extract(api_client).json()["draft_id"]
    url = f"/api/v1/licenses/drafts/{draft_id}"
    assert api_client.get(url, headers=auth(OFFICER)).status_code == 200
    assert api_client.get(url, headers=auth(OTHER)).status_code == 404   # same branch
    assert confirm(api_client, draft_id, who=OTHER).status_code == 404
    assert api_client.get(url, headers=auth(VIEWER)).status_code == 403
    assert api_client.get(url, headers=auth(ADMIN)).status_code == 200   # tenant-wide admin
    assert session.query(Asset).count() == 0
    assert confirm(api_client, draft_id, who=ADMIN).status_code == 201


def test_a_draft_of_another_tenant_is_not_found(api_client, session, people, reads,  # noqa: ANN001
                                                memory_storage) -> None:  # noqa: ANN001
    draft_id = extract(api_client).json()["draft_id"]
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    session.query(LicenseDraft).filter_by(id=draft_id).update({"tenant_id": "other"})
    session.commit()
    assert api_client.get(f"/api/v1/licenses/drafts/{draft_id}",
                          headers=auth(ADMIN)).status_code == 404
    assert confirm(api_client, draft_id, who=ADMIN).status_code == 404


def test_a_draft_expires(api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    draft_id = extract(api_client).json()["draft_id"]
    session.query(LicenseDraft).filter_by(id=draft_id).update(
        {"expires_at": utc_now() - timedelta(seconds=1)})
    session.commit()
    assert confirm(api_client, draft_id).status_code == 410
    assert api_client.get(f"/api/v1/licenses/drafts/{draft_id}",
                          headers=auth(OFFICER)).status_code == 410
    assert session.query(Asset).count() == 0


def test_a_draft_cannot_be_confirmed_after_losing_the_branch(
        api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    from app.models import User, UserRole
    draft_id = extract(api_client).json()["draft_id"]
    officer = session.query(User).filter_by(email=OFFICER).one()
    session.query(UserRole).filter_by(user_id=officer.id).delete()
    session.commit()
    assert confirm(api_client, draft_id).status_code == 403          # no role at all now
    assert session.query(Asset).count() == 0


def test_the_same_license_twice_is_refused(api_client, session, people, reads,  # noqa: ANN001
                                           memory_storage) -> None:  # noqa: ANN001
    assert confirm(api_client, extract(api_client).json()["draft_id"]).status_code == 201
    again = extract(api_client).json()
    assert again["supersedes"]["number"] == "B-100"
    assert confirm(api_client, again["draft_id"]).status_code == 409
    assert session.query(Asset).count() == 1


def test_the_extract_route_counts_against_the_llm_limit() -> None:
    from api.ratelimit import category
    assert category("POST", "/api/v1/licenses/extract") == "llm"
    assert category("POST", "/licenses/upload") == "llm"
    assert category("POST", "/api/v1/licenses/drafts/5/confirm") == "write"


def test_civil_defense_uses_the_same_flow_and_the_rule_is_checked_again(
        api_client, session, people, reads, memory_storage) -> None:  # noqa: ANN001
    balady = confirm(api_client, extract(api_client).json()["draft_id"]).json()
    assert balady["dependency_warnings"] == ["لا توجد شهادة دفاع مدني مسجلة لهذا الفرع"]
    early = (SOON - timedelta(days=30)).isoformat()
    reads["answer"] = {"type": "civil_defense", "number": "CD-1", "expiry_date": early,
                       "confidence": 0.9}
    cd = extract(api_client).json()
    assert cd["extracted"]["kind"] == "civil_defense"
    first = confirm(api_client, cd["draft_id"], kind="civil_defense", number="CD-1",
                    expiry_date=early).json()
    assert first["dependency_warnings"] == [
        "شهادة الدفاع المدني تنتهي قبل ترخيص بلدي — جدّدها أولاً"]
    later = (SOON + timedelta(days=30)).isoformat()
    second = confirm(api_client, extract(api_client).json()["draft_id"],
                     kind="civil_defense", number="CD-2", expiry_date=later).json()
    assert second["dependency_warnings"] == []
    assert len(second["superseded_asset_ids"]) == 1          # the older CD was archived


def test_the_old_one_step_upload_works_but_never_archives(
        api_client, session, people, reads, memory_storage, monkeypatch, tmp_path) -> None:  # noqa: ANN001
    def upload(answer: dict):  # noqa: ANN202
        monkeypatch.setattr("app.extractor.extract", lambda _path: answer)
        return api_client.post("/api/v1/licenses/upload", data={"branch_code": "RYD-001"},
                               headers=auth(OFFICER),
                               files={"file": ("cert.pdf", PDF, "application/pdf")})
    newer = (SOON + timedelta(days=365)).isoformat()
    assert upload({"type": "balady", "number": "B-100",
                   "expiry_date": SOON.isoformat()}).status_code == 201
    refused = upload({"type": "balady", "number": "B-101", "expiry_date": newer})
    assert refused.status_code == 409 and "المراجعة" in refused.json()["detail"]
    assert upload({"type": "signboard", "number": "S-1",
                   "expiry_date": "1447-01-01"}).status_code == 422       # same field rules
    session.expire_all()
    [only] = session.query(Asset).all()
    assert only.superseded_at is None
    spec = api_client.get("/openapi.json").json()
    assert spec["paths"]["/api/v1/licenses/upload"]["post"]["deprecated"] is True


def test_replacing_a_license_with_a_running_case_is_the_managers(
        api_client, session, people, reads, memory_storage, grant) -> None:  # noqa: ANN001
    from app.models import Case
    from app.services.case_opening import open_due_cases
    grant("manager@intake.test", "licensing_manager", "branch", "RYD-001")
    branch = session.query(Branch).filter_by(code="RYD-001").one()
    old = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                expiry_date=riyadh_today() + timedelta(days=20))
    session.add(old)
    session.flush()
    [case] = open_due_cases(session, riyadh_today())
    session.commit()
    draft = extract(api_client).json()
    assert draft["supersedes"]["open_case_id"] == case.id
    assert draft["supersedes"]["case_rule"] == "close"
    refused = confirm(api_client, draft["draft_id"])              # the branch officer
    assert refused.status_code == 403 and "مدير التراخيص" in refused.json()["detail"]
    session.expire_all()
    assert session.query(Asset).count() == 1 and session.get(Case, case.id).state == "open"
    mine = extract(api_client, who="manager@intake.test").json()
    done = confirm(api_client, mine["draft_id"], who="manager@intake.test")
    assert done.status_code == 201 and done.json()["superseded_asset_ids"] == [old.id]
    session.expire_all()
    assert session.get(Case, case.id).state == "closed"


def test_a_bad_model_reply_is_not_written_to_the_log() -> None:
    from app import extractor
    with pytest.raises(extractor.ExtractorError) as failed:
        extractor.parse_json("السجل التجاري 1010-FAKE-777 for the owner, not JSON")
    assert "FAKE-777" not in failed.value.detail and "chars" in failed.value.detail
