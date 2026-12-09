"""Review gate for Dependabot PRs (AGENTS.md "Review gate", docs/SECURITY.md "Dependabot").

A PR opened by dependabot[bot] needs no reviews/<branch>.md when:
  - every commit in base..head is authored by dependabot[bot] (a person's push: normal gate);
  - it only modifies dependency lines: package.json version strings, pyproject.toml requirement
    strings, `image:` lines in docker-compose files, `uses:` lines in .github/workflows, and
    package-lock.json, where every package must resolve to https://registry.npmjs.org/<its
    own name>/ with a sha512 integrity (no lockfile injection); no added/deleted/renamed file;
  - every CI and Security check on the head commit is green.

Two entry points, both run from the default branch's copy of this file, never the PR's:
    dependabot_gate.py eligible <base> <head>   CI "Review gate" job: 0 eligible, 3 not (the
                                                normal gate then decides); no waiting.
    dependabot_gate.py status <head_sha>        .github/workflows/dependabot-gate.yml, on each
                                                completed CI / Security run: posts the commit
                                                status STATUS (pending / success / failure).
The owner reads the diff and merges by hand once STATUS is green (no auto-merge).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from fnmatch import fnmatch
from pathlib import Path

BOT = "dependabot[bot]"
STATUS = "Dependabot gate (CI + Security green)"
REGISTRY = "https://registry.npmjs.org/"
PASSED = {"success", "skipped", "neutral"}
# Checks a Dependabot PR must pass (job names in ci.yml / security.yml).
REQUIRED = ("Review gate (", "Backend (", "Backend - integration", "Secrets scan", "Infra (",
            "Web (", "Security - code", "Security - dependencies", "Security - infra")

_VERSION = r"""[\^~<>=]*\s*v?\d[\w.+\-]*"""
_REQUIREMENT = r"""[A-Za-z0-9][A-Za-z0-9._\-]*(\[[A-Za-z0-9_,\-]+\])?\s*(==|>=|<=|~=|!=|<|>)"""
_NPM = re.compile(rf'^\s*"[^"]+":\s*"{_VERSION}",?\s*$')
_IMAGE = re.compile(r"^\s*image:\s*\S+(\s+#.*)?$")
_USES = re.compile(r"^\s*(-\s+)?uses:\s*\S+(\s+#.*)?$")
# path glob -> regex every added/removed line must match (None: checked as a whole lockfile)
RULES: tuple[tuple[str, re.Pattern[str] | None], ...] = (
    ("package-lock.json", None), ("*/package-lock.json", None),
    ("package.json", _NPM), ("*/package.json", _NPM),
    ("pyproject.toml", re.compile(rf'^\s*"{_REQUIREMENT}[^"]*",?\s*$')),
    ("*docker-compose*.yml", _IMAGE), ("*docker-compose*.yaml", _IMAGE),
    (".github/workflows/*.yml", _USES), (".github/workflows/*.yaml", _USES),
)


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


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


def lockfile_problems(text: str) -> list[str]:
    """Every package of an npm lockfile (v2/v3) comes from the npm registry under its own
    name, with a sha512 integrity. Anything else (git, file:, a tarball URL, another
    registry, a link, a missing hash) is refused."""
    try:
        packages = json.loads(text).get("packages")
    except (ValueError, AttributeError):
        return ["not a JSON lockfile"]
    if not isinstance(packages, dict):
        return ["no `packages` map (lockfileVersion 2 or 3 expected)"]
    problems = []
    for key, entry in packages.items():
        if key == "":
            continue                                     # the project itself
        name = entry.get("name") or key.rsplit("node_modules/", 1)[-1]
        resolved, integrity = entry.get("resolved", ""), entry.get("integrity", "")
        if not resolved.startswith(f"{REGISTRY}{name}/-/"):
            problems.append(f"{key}: resolved {resolved or '(none)'} is not {REGISTRY}{name}/")
        elif not integrity.startswith("sha512-"):
            problems.append(f"{key}: no sha512 integrity")
    return problems


def offending(status: Iterable[tuple[str, str]], patch_of: Callable[[str], str],
              content_of: Callable[[str], str]) -> list[str]:
    """Why the change is not dependency-only (empty: it is). `status` = (code, path) pairs;
    `patch_of(path)` = its -U0 diff, `content_of(path)` = the file at the head."""
    reasons: list[str] = []
    for code, path in status:
        allowed, rule = rule_for(path)
        if code != "M":
            reasons.append(f"{path}: {code} (only modified files are allowed)")
        elif not allowed:
            reasons.append(f"{path}: not a dependency file")
        elif rule is None:
            reasons += [f"{path}: {p}" for p in lockfile_problems(content_of(path))[:5]]
        else:
            bad = [line for line in changed_lines(patch_of(path))
                   if line.strip() and not rule.match(line)]
            if bad:
                reasons.append(f"{path}: not a dependency line: {bad[0].strip()[:120]}")
    return reasons


def bot_only(authors: Iterable[str]) -> bool:
    names = list(authors)
    return bool(names) and all(name == BOT for name in names)


def eligible(base: str, head: str, cwd: Path | None = None) -> list[str]:
    """Reasons the PR is not eligible (empty: dependency-only and authored by Dependabot)."""
    base = git("merge-base", base, head, cwd=cwd).strip()
    authors = [a for a in git("log", "--format=%an", f"{base}..{head}", cwd=cwd).split("\n") if a]
    if not bot_only(authors):
        return [f"a commit in {base[:12]}..{head[:12]} is not authored by {BOT}"]
    status = []
    for row in git("diff", "--name-status", "--no-renames", base, head, cwd=cwd).splitlines():
        code, _, path = row.partition("\t")
        status.append((code[:1], path))
    if not status:
        return ["empty diff"]
    return offending(status, lambda p: git("diff", "-U0", base, head, "--", p, cwd=cwd),
                     lambda p: git("show", f"{head}:{p}", cwd=cwd))


def verdict(runs: list[dict]) -> tuple[str, list[str]]:
    """'success', 'pending' or 'failure' for the head's check runs, with the names behind it."""
    latest: dict[str, dict] = {}
    for run in runs:                                    # a re-run replaces the older run
        name = run.get("name", "")
        if name not in latest or run.get("id", 0) > latest[name].get("id", 0):
            latest[name] = run
    failed = [n for n, r in latest.items()
              if r.get("status") == "completed" and r.get("conclusion") not in PASSED]
    if failed:
        return "failure", failed
    missing = [p for p in REQUIRED if not any(n.startswith(p) for n in latest)]
    running = [n for n, r in latest.items() if r.get("status") != "completed"]
    return ("pending", missing + running) if missing or running else ("success", [])


def decide(reasons: list[str], runs: list[dict]) -> tuple[str, str]:
    """The commit status (state, description) for a Dependabot PR head."""
    if reasons:
        return "failure", f"Needs an independent review: {reasons[0]}"[:140]
    state, names = verdict(runs)
    text = {"success": "Dependency lines only; every CI and Security check is green.",
            "pending": "Dependency lines only; waiting for: ",
            "failure": "Dependency lines only, but red: "}[state]
    return state, (text + ", ".join(names))[:140]


def check_runs(repo: str, sha: str) -> list[dict]:
    out = gh("api", "--paginate", f"repos/{repo}/commits/{sha}/check-runs",
             "--jq", ".check_runs[] | {id, name, status, conclusion}")
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def post_status(repo: str, head: str) -> int:
    """Find the open Dependabot PR at `head` and post STATUS on it; a stale head is skipped."""
    pulls = json.loads(gh("api", f"repos/{repo}/commits/{head}/pulls"))
    pr = next((p for p in pulls if p["state"] == "open" and p["user"]["login"] == BOT
               and p["head"]["sha"] == head), None)
    if pr is None:
        print(f"No open Dependabot PR whose head is {head[:12]}: nothing to do.")
        return 0
    state, text = decide(eligible(f"origin/{pr['base']['ref']}", head), check_runs(repo, head))
    gh("api", "-X", "POST", f"repos/{repo}/statuses/{head}", "-f", f"state={state}",
       "-f", f"context={STATUS}", "-f", f"description={text}")
    print(f"PR #{pr['number']}: {state}: {text}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "eligible":
        reasons = eligible(argv[1], argv[2])
        if reasons:
            print("Not a dependency-only Dependabot PR; the normal review gate applies:")
            print("\n".join(f"  - {r}" for r in reasons))
            return 3
        print(f"Dependency-only Dependabot PR. Merge only when the commit status '{STATUS}' "
              "is green (it is set once CI and Security finish).")
        return 0
    if len(argv) == 2 and argv[0] == "status":
        return post_status(os.environ["REPO"], argv[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
