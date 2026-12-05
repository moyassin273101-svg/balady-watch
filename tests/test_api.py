"""API tests: in-memory DB via dependency override, extractor mocked (no network)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from app.models import Branch, Company, License
from app.tenancy import DEFAULT_TENANT_ID as T


@pytest.fixture
def client(session_factory, monkeypatch, tmp_path):
    def _db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    api_main.app.dependency_overrides[api_main.get_db] = _db
    monkeypatch.setattr(api_main, "UPLOAD_DIR", tmp_path / "uploads")
    yield TestClient(api_main.app)
    api_main.app.dependency_overrides.clear()


@pytest.fixture
def seeded(session):
    co = Company(tenant_id=T, name="Demo")
    session.add(co)
    session.flush()
    b1 = Branch(tenant_id=T, company_id=co.id, code="RYD-001", name="فرع العليا", city="الرياض")
    b2 = Branch(tenant_id=T, company_id=co.id, code="JED-014", name="فرع التحلية", city="جدة")
    session.add_all([b1, b2])
    session.flush()
    t = date.today()
    session.add_all([
        License(tenant_id=T, branch_id=b1.id, type="balady", expiry_date=t + timedelta(days=5)),
        License(tenant_id=T, branch_id=b1.id, type="civil_defense", expiry_date=t + timedelta(days=200)),
        License(tenant_id=T, branch_id=b2.id, type="balady", expiry_date=t + timedelta(days=400),
                status="renewing"),
    ])
    session.commit()


def test_list_branches(client, seeded):
    r = client.get("/branches")
    assert r.status_code == 200
    assert [b["code"] for b in r.json()] == ["JED-014", "RYD-001"]


def test_list_licenses_all_and_filtered(client, seeded):
    all_ = client.get("/licenses").json()
    assert len(all_) == 3
    assert all_[0]["days_left"] == 5
    assert all_[0]["branch_code"] == "RYD-001"
    renewing = client.get("/licenses", params={"status": "renewing"}).json()
    assert [l["branch_code"] for l in renewing] == ["JED-014"]


def test_list_licenses_rejects_unknown_status(client, seeded):
    assert client.get("/licenses", params={"status": "bogus"}).status_code == 422


def test_check_creates_alerts_and_jobs_then_dedupes(client, seeded):
    r = client.post("/check")
    assert r.status_code == 200
    body = r.json()
    assert [a["level"] for a in body["alerts"]] == ["critical"]
    assert body["renewal_jobs_queued"] == 1

    again = client.post("/check").json()
    assert again["alerts"] == []
    assert again["renewal_jobs_queued"] == 1

    jobs = client.get("/renewal-jobs").json()
    assert len(jobs) == 1
    assert jobs[0]["branch_code"] == "RYD-001"
    assert jobs[0]["license_type"] == "balady"
    assert client.get("/renewal-jobs", params={"status": "done"}).json() == []


def _upload(client, name="cert.pdf", branch="RYD-001", content=b"%PDF-1.4 fake"):
    return client.post("/licenses/upload", data={"branch_code": branch},
                       files={"file": (name, content, "application/pdf")})


def test_upload_creates_license(client, seeded, monkeypatch):
    seen = {}

    def fake_extract(path):
        seen["path"] = path
        return {"type": "signboard", "number": "SB-9", "issue_date": "2025-06-01",
                "expiry_date": "2027-06-01", "confidence": 0.93}

    monkeypatch.setattr("app.extractor.extract", fake_extract)
    r = _upload(client)
    assert r.status_code == 201, r.text
    lic = r.json()["license"]
    assert lic["type"] == "signboard"
    assert lic["expiry_date"] == "2027-06-01"
    assert seen["path"].endswith(".pdf")
    assert len(client.get("/licenses").json()) == 4


def test_upload_missing_expiry_returns_422_arabic(client, seeded, monkeypatch):
    monkeypatch.setattr("app.extractor.extract", lambda _p: {"type": "balady",
                                                              "expiry_date": None})
    r = _upload(client)
    assert r.status_code == 422
    assert "تاريخ الانتهاء" in r.json()["detail"]
    assert len(client.get("/licenses").json()) == 3


def test_upload_unknown_branch_404(client, seeded, monkeypatch):
    monkeypatch.setattr("app.extractor.extract", lambda _p: pytest.fail("should not extract"))
    r = _upload(client, branch="NOPE-1")
    assert r.status_code == 404
    assert "غير موجود" in r.json()["detail"]


def test_upload_rejects_unsupported_type(client, seeded, monkeypatch):
    monkeypatch.setattr("app.extractor.extract", lambda _p: pytest.fail("should not extract"))
    assert _upload(client, name="cert.exe").status_code == 415


def test_upload_rejects_empty_file(client, seeded):
    assert _upload(client, content=b"").status_code == 400


def test_upload_extractor_failure_returns_502(client, seeded, monkeypatch):
    def boom(_p):
        raise RuntimeError("anthropic down")

    monkeypatch.setattr("app.extractor.extract", boom)
    r = _upload(client)
    assert r.status_code == 502
    assert "تعذّر" in r.json()["detail"]


def test_upload_extractor_error_message_is_passed_through(client, seeded, monkeypatch):
    from app.extractor import ExtractorError

    def no_key(_p):
        raise ExtractorError("GEMINI_API_KEY غير مضبوط في ملف .env")

    monkeypatch.setattr("app.extractor.extract", no_key)
    r = _upload(client)
    assert r.status_code == 502
    assert "GEMINI_API_KEY" in r.json()["detail"]


@pytest.mark.parametrize(("kind", "status"), [("rate_limit", 429), ("too_large", 413),
                                              ("auth", 502), ("model_not_found", 502)])
def test_upload_maps_extractor_error_kinds(client, seeded, monkeypatch, kind, status):
    from app.extractor import ExtractorError

    def fail(_p):
        raise ExtractorError("رسالة", kind=kind, detail="tech")

    monkeypatch.setattr("app.extractor.extract", fail)
    assert _upload(client).status_code == status
