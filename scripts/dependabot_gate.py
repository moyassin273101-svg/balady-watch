"""Review gate for Dependabot PRs (AGENTS.md "Review gate", docs/SECURITY.md "Dependabot").

A PR opened by dependabot[bot] passes the review gate without reviews/<branch>.md only when:
  - every commit in base..head is authored by dependabot[bot] (a person's push falls back to
    the normal gate);
  - it only modifies dependency lines: package.json version strings, package-lock.json,
    pyproject.toml requirement strings, `image:` lines in docker-compose files and `uses:`
    lines in .github/workflows (no added, deleted or renamed file);
  - every other check run on the head commit (CI and Security) ends in success, skipped or
    neutral. The gate waits for them, so a red check keeps the gate red.
Anything else: exit 3 and CI runs the normal gate (scripts/review_gate.py), which refuses a PR
without an independent review. The owner reads the diff and merges by hand (no auto-merge).

Usage (CI, run from the base branch's copy of this file, never the PR's):
    dependabot_gate.py <base_sha> <head_sha>       exit 0 pass, 1 checks failed, 3 not eligible
Needs GH_TOKEN (checks: read), REPO and SELF_CHECK (this job's check-run name) for the wait.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from fnmatch import fnmatch
from pathlib import Path

BOT = "dependabot[bot]"
PASSED = {"success", "skipped", "neutral"}
# The checks a Dependabot PR must pass besides this gate (job names in ci.yml / security.yml).
REQUIRED = ("Backend (", "Backend - integration", "Secrets scan", "Infra (", "Web (",
            "Security - code", "Security - dependencies", "Security - infra")

_VERSION = r"""[\^~<>=]*\s*v?\d[\w.+\-]*"""
_REQUIREMENT = r"""[A-Za-z0-9][A-Za-z0-9._\-]*(\[[A-Za-z0-9_,\-]+\])?\s*(==|>=|<=|~=|!=|<|>)"""
# path glob -> regex every added/removed line of that file must match (None: any line)
RULES: tuple[tuple[str, re.Pattern[str] | None], ...] = (
    ("package-lock.json", None),
    ("*/package-lock.json", None),
    ("package.json", re.compile(rf'^\s*"[^"]+":\s*"(npm:[^"]*@)?{_VERSION}",?\s*$')),
    ("*/package.json", re.compile(rf'^\s*"[^"]+":\s*"(npm:[^"]*@)?{_VERSION}",?\s*$')),
    ("pyproject.toml", re.compile(rf'^\s*"{_REQUIREMENT}[^"]*",?\s*$')),
    ("*docker-compose*.yml", re.compile(r"^\s*image:\s*\S+(\s+#.*)?$")),
    ("*docker-compose*.yaml", re.compile(r"^\s*image:\s*\S+(\s+#.*)?$")),
    (".github/workflows/*.yml", re.compile(r"^\s*(-\s+)?uses:\s*\S+(\s+#.*)?$")),
    (".github/workflows/*.yaml", re.compile(r"^\s*(-\s+)?uses:\s*\S+(\s+#.*)?$")),
)


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def rule_for(path: str) -> tuple[bool, re.Pattern[str] | None]:
    """(allowed, line rule) for a changed file path."""
    for glob, rule in RULES:
        if fnmatch(path, glob):
            return True, rule
    return False, None


def changed_lines(patch: str) -> list[str]:
    """The added and removed lines of a unified diff (headers excluded)."""
    return [line[1:] for line in patch.splitlines()
            if line[:1] in "+-" and not line.startswith(("+++", "---"))]


def offending(status: Iterable[tuple[str, str]], patch_of: Callable[[str], str]) -> list[str]:
    """Why the change is not dependency-only (empty: it is). `status` = (code, path) pairs."""
    reasons: list[str] = []
    for code, path in status:
        allowed, rule = rule_for(path)
        if code != "M":
            reasons.append(f"{path}: {code} (only modified files are allowed)")
        elif not allowed:
            reasons.append(f"{path}: not a dependency file")
        elif rule is not None:
            bad = [line for line in changed_lines(patch_of(path)) if line.strip()
                   and not rule.match(line)]
            if bad:
                reasons.append(f"{path}: not a dependency line: {bad[0].strip()[:120]}")
    return reasons


def bot_only(authors: Iterable[str]) -> bool:
    names = list(authors)
    return bool(names) and all(name == BOT for name in names)


def eligible(base: str, head: str, cwd: Path | None = None) -> list[str]:
    """Reasons the PR is not eligible (empty: dependency-only and authored by Dependabot)."""
    authors = git("log", "--format=%an", f"{base}..{head}", cwd=cwd).split("\n")
    if not bot_only(a for a in authors if a):
        return [f"a commit in {base[:12]}..{head[:12]} is not authored by {BOT}"]
    status = []
    for row in git("diff", "--name-status", "--no-renames", base, head, cwd=cwd).splitlines():
        code, _, path = row.partition("\t")
        status.append((code[:1], path))
    if not status:
        return ["empty diff"]
    return offending(status, lambda p: git("diff", "-U0", base, head, "--", p, cwd=cwd))


def verdict(runs: list[dict], self_name: str) -> tuple[str, list[str]]:
    """'pass', 'wait' or 'fail' for the check runs of the head, with the names behind it."""
    latest: dict[str, dict] = {}
    for run in runs:                                    # a re-run replaces the older run
        name = run.get("name", "")
        if name != self_name and (name not in latest
                                  or run.get("id", 0) > latest[name].get("id", 0)):
            latest[name] = run
    failed = [n for n, r in latest.items()
              if r.get("status") == "completed" and r.get("conclusion") not in PASSED]
    if failed:
        return "fail", failed
    missing = [p for p in REQUIRED if not any(n.startswith(p) for n in latest)]
    pending = [n for n, r in latest.items() if r.get("status") != "completed"]
    if missing or pending:
        return "wait", missing + pending
    return "pass", []


def check_runs(repo: str, sha: str) -> list[dict]:
    out = subprocess.run(["gh", "api", "--paginate", f"repos/{repo}/commits/{sha}/check-runs",
                          "--jq", ".check_runs[] | {id, name, status, conclusion}"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def wait_for_checks(fetch: Callable[[], list[dict]], self_name: str, timeout: float = 3600,
                    every: float = 30, sleep: Callable[[float], None] = time.sleep) -> int:
    waited = 0.0
    while True:
        state, names = verdict(fetch(), self_name)
        if state == "pass":
            print("Every CI and Security check passed.")
            return 0
        if state == "fail":
            print(f"::error::Checks failed: {', '.join(names)}. Fix them or close the PR.")
            return 1
        if waited >= timeout:
            print(f"::error::Timed out waiting for: {', '.join(names)}.")
            return 1
        sleep(every)
        waited += every


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    base, head = argv
    reasons = eligible(git("merge-base", base, head).strip(), head)
    if reasons:
        print("Not a dependency-only Dependabot PR; the normal review gate applies:")
        for reason in reasons:
            print(f"  - {reason}")
        return 3
    print("Dependency-only Dependabot PR: no review file needed; waiting for CI and Security.")
    repo, self_name = os.environ["REPO"], os.environ["SELF_CHECK"]
    return wait_for_checks(lambda: check_runs(repo, head), self_name)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
