"""Headless smoke tests for the Streamlit pages (AppTest, seeded in-memory DB)."""
import sys
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "dashboard"
sys.path.insert(0, str(DASH))

import ui_common  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from app.models import Alert, License  # noqa: E402
from app.services.seed import seed_demo  # noqa: E402


@pytest.fixture
def seeded_ui(monkeypatch, session_factory, session):
    seed_demo(session)
    monkeypatch.setattr(ui_common, "SessionLocal", session_factory)
    monkeypatch.setattr(ui_common, "init_db", lambda: None)
    return session


def _run(page: str) -> AppTest:
    at = AppTest.from_file(str(DASH / "views" / page), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def test_entrypoint_renders(seeded_ui):
    at = AppTest.from_file(str(DASH / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "لوحة متابعة التراخيص"


def test_home_page(seeded_ui):
    at = _run("home.py")
    html = " ".join(m.value for m in at.markdown)
    assert "إجمالي التراخيص" in html
    assert "محتاج تتصرف النهارده" in at.subheader[0].value


def test_licenses_page_filters(seeded_ui):
    at = _run("licenses.py")
    assert len(at.dataframe) == 1
    at.selectbox[0].set_value("جدة").run()
    assert not at.exception
    assert set(at.dataframe[0].value["المدينة"]) == {"جدة"}


def test_alerts_page_run_check(seeded_ui):
    at = _run("alerts.py")
    assert seeded_ui.query(Alert).count() == 0
    at.button[0].click().run()
    assert not at.exception
    assert seeded_ui.query(Alert).count() > 0
    assert "تنبيه جديد" in at.success[0].value
    assert len(at.dataframe) == 1


def test_upload_page_save_flow(seeded_ui, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(str(DASH / "views" / "upload.py"), default_timeout=30)
    at.session_state["extraction"] = {
        "data": {"type": "signboard", "number": "SB-1", "issue_date": "2026-01-01",
                 "expiry_date": "2028-01-01", "confidence": 0.9,
                 "uncertain_fields": ["number"]},
        "path": str(tmp_path / "c.pdf"), "name": "c.pdf", "branch": "RYD-001",
    }
    at.run()
    assert not at.exception, at.exception
    assert any("غير مؤكدة" in c.value for c in at.caption)
    before = seeded_ui.query(License).count()
    next(b for b in at.button if b.label == "حفظ الترخيص").click().run()
    assert not at.exception, at.exception
    assert "تم حفظ الترخيص" in at.success[0].value
    seeded_ui.expire_all()
    assert seeded_ui.query(License).count() == before + 1
