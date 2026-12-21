"""scripts/ai_review_fallback.py: when CodeRabbit counts as done, failed or still pending."""
from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[1] / "scripts" / "ai_review_fallback.py"
_spec = importlib.util.spec_from_file_location("ai_review_fallback", _PATH)
assert _spec and _spec.loader
fb = importlib.util.module_from_spec(_spec)
sys.modules["ai_review_fallback"] = fb
_spec.loader.exec_module(fb)

SHA = "a" * 40
SINCE = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
RABBIT = {"login": "coderabbitai[bot]"}


def _decide(reviews: list | None = None, comments: list | None = None,
            checks: list | None = None, statuses: list | None = None) -> str:
    return fb.decide(reviews or [], comments or [], checks or [], statuses or [], SHA, SINCE)[0]


def test_a_review_on_the_head_commit_is_done() -> None:
    assert _decide([{"user": RABBIT, "commit_id": SHA, "body": "Actionable comments: 2"}]) == fb.DONE


def test_a_review_on_an_older_commit_or_by_someone_else_is_pending() -> None:
    assert _decide([{"user": RABBIT, "commit_id": "b" * 40, "body": "ok"}]) == fb.PENDING
    assert _decide([{"user": {"login": "someone"}, "commit_id": SHA, "body": "ok"}]) == fb.PENDING


@pytest.mark.parametrize("body", [
    "Rate limit exceeded: please wait 12 minutes",
    "Review limit reached for this organization",
    "Review skipped: too many files",
    "Reviews paused",
])
def test_a_limit_or_skip_notice_is_failed(body: str) -> None:
    fresh = {"user": RABBIT, "updated_at": "2026-12-21T10:05:00Z", "body": body}
    assert _decide(comments=[fresh]) == fb.FAILED
    assert _decide([{"user": RABBIT, "commit_id": SHA, "body": body}]) == fb.FAILED


def test_an_old_limit_notice_from_an_earlier_push_is_ignored() -> None:
    old = {"user": RABBIT, "updated_at": "2026-12-20T10:00:00Z", "body": "Rate limit exceeded"}
    assert _decide(comments=[old]) == fb.PENDING


def test_checks_and_statuses() -> None:
    ok = {"app": {"slug": "coderabbitai"}, "name": "CodeRabbit", "status": "completed",
          "conclusion": "success", "output": {"title": "Review completed"}}
    assert _decide(checks=[ok]) == fb.DONE
    assert _decide(checks=[{**ok, "conclusion": "failure"}]) == fb.FAILED
    assert _decide(checks=[{**ok, "status": "in_progress"}]) == fb.PENDING
    assert _decide(checks=[{**ok, "output": {"title": "Review skipped"}}]) == fb.FAILED
    assert _decide(checks=[{**ok, "app": {"slug": "github-actions"}, "name": "CI"}]) == fb.PENDING
    assert _decide(statuses=[{"context": "CodeRabbit", "state": "success"}]) == fb.DONE
    assert _decide(statuses=[{"context": "CodeRabbit", "state": "error"}]) == fb.FAILED
    assert _decide(statuses=[{"context": "CodeRabbit", "state": "pending",
                              "description": "Review rate limit exceeded"}]) == fb.FAILED
    assert _decide(statuses=[{"context": "CodeRabbit", "state": "pending"}]) == fb.PENDING


def _api(reviews: list[Any], fail_first: bool = False) -> Any:
    calls = {"n": 0}

    def get(path: str) -> Any:
        calls["n"] += 1
        if fail_first and calls["n"] == 1:
            raise OSError("flaky")
        if path.startswith("pulls/"):
            return reviews
        return {"check_runs": []} if "check-runs" in path else []
    return get


def test_poll_times_out_as_failed_and_sleeps_between_polls() -> None:
    sleeps: list[float] = []
    state, why = fb.poll(_api([]), 1, SHA, SINCE, sleep=sleeps.append, polls=3)
    assert state == fb.FAILED and "20 minutes" in why
    assert sleeps == [fb.POLL_SECONDS, fb.POLL_SECONDS]
    assert fb.TIMEOUT_MINUTES * 60 // fb.POLL_SECONDS == 20


def test_poll_retries_an_api_error_and_stops_when_done() -> None:
    review = [{"user": RABBIT, "commit_id": SHA, "body": "LGTM"}]
    assert fb.poll(_api(review, fail_first=True), 1, SHA, SINCE,
                   sleep=lambda _: None, polls=3)[0] == fb.DONE


def test_report_writes_the_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out, summary = tmp_path / "out", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert fb.report(fb.DONE, "x") == "coderabbit"
    assert fb.report(fb.FAILED, "y") == "pr-agent"
    assert out.read_text(encoding="utf-8") == "reviewer=coderabbit\nreviewer=pr-agent\n"
    assert "PR-Agent" in summary.read_text(encoding="utf-8")
