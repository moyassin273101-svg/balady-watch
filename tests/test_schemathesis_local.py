"""The local schemathesis runner (scripts/schemathesis_local.py): parsing, redaction, offline."""
from scripts import schemathesis_local as st

OUTPUT = """
=================================== FAILURES ===================================
_____________________ GET /cases/{case_id}/events/stream _____________________
1. Test Case ID: 82kCJu

- ST108 SSE event violates schema

    Event #0: {"data": "..."} is not valid under any of the schemas

Reproduce with:

    curl -X GET -H 'Authorization: [Filtered]' http://host/cases/2/events/stream

_________________________ POST /licenses/upload _________________________
1. Test Case ID: aaa

- ST101 Server error

[502] Bad Gateway:

2. Test Case ID: bbb

- ST103 Undocumented HTTP status code

    Received: 418

Failures:
"""


def test_failures_are_grouped_per_check() -> None:
    found = st.failures(OUTPUT)
    assert sorted(found) == ["ST101", "ST103", "ST108"]
    assert found["ST108"] == [("GET /cases/{case_id}/events/stream",
                               'Event #0: {"data": "..."} is not valid under any of the schemas')]
    assert found["ST101"][0][0] == "POST /licenses/upload"
    assert found["ST103"] == [("POST /licenses/upload", "Received: 418")]
    assert st.failures("no failures section") == {}


def test_summary_counts() -> None:
    text = st.summary(st.failures(OUTPUT))
    assert "| ST101 | 1 |" in text and "| ST108 | 1 |" in text


def test_secrets_are_redacted() -> None:
    assert st.redact("Bearer abc.def pw=hunter", ["abc.def", "hunter", ""]) \
        == "Bearer [REDACTED] pw=[REDACTED]"


def test_the_scan_api_has_no_outside_keys() -> None:
    for key in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY",
                "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        assert st.OFFLINE[key] == ""
    assert st.OFFLINE["AGENT_MODEL"] == "scripted"
    assert st.OFFLINE["LLM_PROVIDER"] == "fake" and st.OFFLINE["APP_ENV"] == "test"
