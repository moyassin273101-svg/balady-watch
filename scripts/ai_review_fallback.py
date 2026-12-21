"""AI PR review failover (docs/REVIEW_GATE.md "AI review on GitHub"): CodeRabbit first;
PR-Agent only when CodeRabbit did not review the PR's head commit.

Run by .github/workflows/pr-agent.yml, job "AI review fallback", inside a pull_request run:
    python scripts/ai_review_fallback.py <pr number> <head sha>
It polls the GitHub API with the job's read-only GITHUB_TOKEN and writes
`reviewer=coderabbit` or `reviewer=pr-agent` to GITHUB_OUTPUT, plus one line to the job
summary. Exit 0 either way: the job is advisory and never blocks a merge.

CodeRabbit is DONE when it posted a review on the head SHA (not a limit notice) or its check
run / commit status for that SHA succeeded. It FAILED when its review, comment, check or
status says it hit a limit or skipped the PR, when its check failed or was cancelled, or
when nothing arrived within TIMEOUT_MINUTES.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

# --- Settings (the one place to change detection) ---------------------------------------
TIMEOUT_MINUTES = 20
POLL_SECONDS = 60
CODERABBIT_LOGINS = ("coderabbitai[bot]", "coderabbitai")
CODERABBIT_NAME = "coderabbit"            # in a check run's app slug/name or a status context
# A CodeRabbit text with one of these did not review the code (case-insensitive).
LIMIT_PATTERNS = (r"rate limit", r"review limit", r"usage limit", r"limit (has been )?(reached|exceeded)",
                  r"review(s)? (was |were )?skipped", r"skipping review", r"\bskipped\b",
                  r"reviews? paused")
# ------------------------------------------------------------------------------------------

DONE, FAILED, PENDING = "done", "failed", "pending"
LIMIT = re.compile("|".join(LIMIT_PATTERNS), re.IGNORECASE)
Get = Callable[[str], Any]


def _is_rabbit(login: object) -> bool:
    return str(login or "").lower() in CODERABBIT_LOGINS


def _when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def decide(reviews: list[dict], comments: list[dict], checks: list[dict],
           statuses: list[dict], head_sha: str, since: datetime) -> tuple[str, str]:
    """(DONE | FAILED | PENDING, why) from what the API returned for this head SHA."""
    for c in comments:            # a limit notice is a comment that CodeRabbit edits in place
        if (_is_rabbit((c.get("user") or {}).get("login"))
                and _when(c.get("updated_at") or "1970-01-01T00:00:00Z") >= since
                and LIMIT.search(c.get("body") or "")):
            return FAILED, "CodeRabbit posted a limit or skip notice"
    for r in reviews:
        if _is_rabbit((r.get("user") or {}).get("login")) and r.get("commit_id") == head_sha:
            if LIMIT.search(r.get("body") or ""):
                return FAILED, "CodeRabbit's review is a limit or skip notice"
            return DONE, "CodeRabbit reviewed the head commit"
    for c in checks:
        app = str((c.get("app") or {}).get("slug") or "") + " " + str(c.get("name") or "")
        if CODERABBIT_NAME not in app.lower() or c.get("status") != "completed":
            continue
        text = json.dumps(c.get("output") or {})
        if c.get("conclusion") == "success" and not LIMIT.search(text):
            return DONE, "CodeRabbit's check succeeded"
        return FAILED, f"CodeRabbit's check concluded {c.get('conclusion')}"
    for s in statuses:
        if CODERABBIT_NAME not in str(s.get("context") or "").lower():
            continue
        text = str(s.get("description") or "")
        if s.get("state") in ("failure", "error") or LIMIT.search(text):
            return FAILED, f"CodeRabbit's status: {s.get('state')} ({text[:80]})"
        if s.get("state") == "success":
            return DONE, "CodeRabbit's status succeeded"
    return PENDING, "nothing from CodeRabbit yet"


def api_get(repo: str, token: str) -> Get:
    def get(path: str) -> Any:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310 - fixed https host
            return json.load(resp)
    return get


def poll(get: Get, pr: int, sha: str, since: datetime,
         sleep: Callable[[float], None] = time.sleep, polls: int | None = None) -> tuple[str, str]:
    """Ask until CodeRabbit is DONE or FAILED; FAILED after TIMEOUT_MINUTES of nothing."""
    rounds = polls if polls is not None else TIMEOUT_MINUTES * 60 // POLL_SECONDS
    for n in range(rounds):
        try:
            state, why = decide(get(f"pulls/{pr}/reviews?per_page=100"),
                                get(f"issues/{pr}/comments?per_page=100"),
                                get(f"commits/{sha}/check-runs?per_page=100")["check_runs"],
                                get(f"commits/{sha}/statuses?per_page=100"), sha, since)
        except Exception as e:     # noqa: BLE001 - a flaky API call is retried next poll
            state, why = PENDING, f"API error: {type(e).__name__}"
        if state != PENDING:
            return state, why
        if n + 1 < rounds:
            sleep(POLL_SECONDS)
    return FAILED, f"nothing from CodeRabbit in {TIMEOUT_MINUTES} minutes"


def report(state: str, why: str) -> str:
    reviewer = "coderabbit" if state == DONE else "pr-agent"
    line = (f"AI review: CodeRabbit reviewed this commit ({why}); PR-Agent not needed."
            if state == DONE else f"AI review: {why}; PR-Agent (Gemini, DeepSeek fallback) runs.")
    for var, text in (("GITHUB_OUTPUT", f"reviewer={reviewer}\n"),
                      ("GITHUB_STEP_SUMMARY", line + "\n")):
        if os.getenv(var):
            with open(os.environ[var], "a", encoding="utf-8") as f:
                f.write(text)
    print(line)
    return reviewer


def main(argv: list[str]) -> int:
    pr, sha = int(argv[1]), argv[2]
    since = datetime.now(UTC) - timedelta(minutes=2)
    get = api_get(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
    report(*poll(get, pr, sha, since))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
