"""LLM_PROVIDER=fake: a deterministic offline extractor for scans, CI and local runs.

Every file gives the same valid extraction, with no network call, so POST /licenses/upload
is really exercised (schemathesis, the weekly scan) without an LLM key. Allowed only when
APP_ENV is development, local or test: the API refuses to start with it anywhere else
(app/llm_startup.py), and the call itself refuses too.
"""
import json

from app.runtime import app_env, is_local

FAKE = "fake"
FAKE_RESULT: dict = {
    "type": "balady",
    "number": "FAKE-0001",
    "issue_date": "2026-01-01",
    "expiry_date": "2027-01-01",
    "branch_name": "فرع تجريبي",
    "city": "الرياض",
    "municipality": "أمانة منطقة الرياض",
    "confidence": 1.0,
    "uncertain_fields": [],
}


def refused_reason() -> str:
    return (f"LLM_PROVIDER=fake is for local runs and tests only (APP_ENV is {app_env()!r}; "
            "allowed: development, local, test)")


def call_fake(_data: bytes, _mime: str, _prompt: str) -> str:
    """The extractor provider call: the fixed result as the model's JSON text."""
    if not is_local():
        from app.extractor import ExtractorError
        raise ExtractorError("مزوّد الاستخراج التجريبي غير مسموح في هذه البيئة", kind="config",
                             detail=refused_reason())
    return json.dumps(FAKE_RESULT, ensure_ascii=False)
