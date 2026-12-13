"""Review gate for Dependabot PRs (AGENTS.md "Review gate", docs/SECURITY.md "Dependabot").

A PR opened by dependabot[bot] needs no reviews/<branch>.md when:
  - GitHub itself says the PR's author is dependabot[bot] and its head branch is in this
    repository, not a fork (pr_refusal: the REST API for `status`, the event payload for
    `eligible`; never the commit author, which anyone can write);
  - every commit in base..head is authored by dependabot[bot] (a person's push: normal gate);
  - it only modifies dependency lines: package.json version strings, pyproject.toml requirement
    strings, `image:` lines in docker-compose files, `uses:` lines in .github/workflows, and
    pnpm-lock.yaml, where every package must resolve to the npm registry under its own name
    with a sha512 integrity (no lockfile injection; scripts/pnpm_gate.py); no
    added/deleted/renamed file. A package-lock.json is always refused, by name: web/ uses
    pnpm, and nothing checks an npm lockfile any more;
  - every CI and Security check on the head commit is green.

Two entry points, both run from the default branch's copy of this file, never the PR's:
    dependabot_gate.py eligible <base> <head>   CI "Review gate" job: 0 eligible, 3 not (the
                                                normal gate then decides); no waiting.
                                                Only inside a pull_request workflow run:
                                                it reads the PR from GITHUB_EVENT_PATH and
                                                GITHUB_REPOSITORY (without them: exit 3).
    dependabot_gate.py status <head_sha>        .github/workflows/dependabot-gate.yml, on each
                                                completed CI / Security run: posts the commit
                                                status STATUS (pending / success / failure).
The owner reads the diff and merges by hand once STATUS is green (no auto-merge).
"""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from fnmatch import fnmatch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))    # the modules beside this file

BOT = "dependabot[bot]"
BOT_EMAIL = "49699333+dependabot[bot]@users.noreply.github.com"
STATUS = "Dependabot gate (CI + Security green)"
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
    ("pnpm-lock.yaml", None), ("*/pnpm-lock.yaml", None),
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
    """The added and removed lines of a unified diff, with their sign. Headers end at the
    first hunk (`@@`): after it every +/- line is content, even `+++x` or `---x`."""
    lines, in_hunks = [], False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            in_hunks = False
        elif line.startswith("@@"):
            in_hunks = True
        elif in_hunks and line[:1] in "+-":
            lines.append(line)
    return lines


def new_keys(lines: list[str]) -> set[str]:
    """package.json keys added or removed (not just given a new value): a new or dropped
    dependency is not a version bump."""
    keys: dict[str, set[str]] = {"+": set(), "-": set()}
    for line in lines:
        key = re.match(r'^\s*"([^"]+)"', line[1:])
        if key:
            keys[line[0]].add(key.group(1))
    return keys["+"] ^ keys["-"]


NPM_LOCK = "package-lock.json"
NPM_LOCK_REFUSED = ("an npm lockfile is not accepted: web/ uses pnpm (pnpm-lock.yaml) and "
                    "nothing checks a package-lock.json")


def lock_problems(path: str, content_of: Callable[[str], str], base_of: Callable[[str], str],
                  messages: str) -> list[str]:
    """The pnpm lockfile rules (pnpm_gate.py + pnpm_lock.py), loaded only when a lockfile
    changed. Rules that cannot be loaded (a copy of this file without them) are a refusal."""
    try:
        rules = importlib.import_module("pnpm_gate")
    except Exception as error:  # noqa: BLE001 - any load failure means "not eligible"
        return [f"the pnpm lockfile rules could not be loaded ({type(error).__name__})"]
    return rules.lock_problems(path, content_of, base_of, messages)


def offending(status: Iterable[tuple[str, str]], patch_of: Callable[[str], str],
              content_of: Callable[[str], str],
              base_of: Callable[[str], str] = lambda _: "", messages: str = "") -> list[str]:
    """Why the change is not dependency-only (empty: it is). `status` = (code, path) pairs;
    `patch_of(path)` = its diff, `content_of` / `base_of` = the file at the head / base,
    `messages` = the commit messages (pnpm: the versions Dependabot announces)."""
    reasons: list[str] = []
    for code, path in status:
        allowed, rule = rule_for(path)
        if path.rsplit("/", 1)[-1].lower() == NPM_LOCK:
            reasons.append(f"{path}: {NPM_LOCK_REFUSED}")
        elif code != "M":
            reasons.append(f"{path}: {code} (only modified files are allowed)")
        elif not allowed:
            reasons.append(f"{path}: not a dependency file")
        elif rule is None:
            problems = lock_problems(path, content_of, base_of, messages)
            reasons += [f"{path}: {p}" for p in problems[:5]]
        else:
            lines = changed_lines(patch_of(path))
            bad = [line[1:] for line in lines if line[1:].strip() and not rule.match(line[1:])]
            if bad:
                reasons.append(f"{path}: not a dependency line: {bad[0].strip()[:120]}")
            elif rule is _NPM and (keys := new_keys(lines)):
                reasons.append(f"{path}: adds or removes {', '.join(sorted(keys))}")
    return reasons


def bot_only(authors: Iterable[str]) -> bool:
    """Every commit is Dependabot's (`name <email>`). Git identities are free text, so this only
    catches a person's push to the branch; pr_refusal() (the PR as GitHub reports it) is the
    real check of who opened the PR and from where."""
    names = list(authors)
    return bool(names) and all(name == f"{BOT} <{BOT_EMAIL}>" for name in names)


def pr_refusal(pr: dict | None, repo: str, head: str) -> str | None:
    """Why this PR never passes as Dependabot's (None: it may). `pr` is GitHub's own pull
    request object (REST API or the workflow's event payload), never git metadata: a commit's
    author name and email can be forged, and in a public repository a fork can name its branch
    dependabot/*. The author must be the bot and the head branch must live in this repository."""
    if not isinstance(pr, dict) or not repo:
        return "no pull request data from GitHub (the PR author and head repository are unknown)"
    user, tip = pr.get("user") or {}, pr.get("head") or {}
    if user.get("login") != BOT or user.get("type") != "Bot":
        return f"the PR author ({user.get('login') or 'unknown'}) is not {BOT}"
    source = (tip.get("repo") or {}).get("full_name") or ""
    if source.lower() != repo.lower():
        return f"the PR's head repository ({source or 'unknown'}) is not {repo}: a fork"
    if tip.get("sha") != head:
        return f"the PR's head is not {head[:12]}"
    return None


def event_pr() -> dict | None:
    """The pull request of the workflow event (GITHUB_EVENT_PATH, written by the runner)."""
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    except (KeyError, OSError, ValueError):
        return None
    return event.get("pull_request") if isinstance(event, dict) else None


def eligible(base: str, head: str, cwd: Path | None = None) -> list[str]:
    """Reasons the PR is not eligible (empty: dependency-only and authored by Dependabot)."""
    base = git("merge-base", base, head, cwd=cwd).strip()
    authors = [a for a in git("log", "--format=%an <%ae>", f"{base}..{head}", cwd=cwd).split("\n") if a]
    if not bot_only(authors):
        return [f"a commit in {base[:12]}..{head[:12]} is not authored by {BOT}"]
    status = []
    for row in git("diff", "--name-status", "--no-renames", base, head, cwd=cwd).splitlines():
        code, _, path = row.partition("\t")
        status.append((code[:1], path))
    if not status:
        return ["empty diff"]
    return offending(status, lambda p: git("diff", "-U0", base, head, "--", p, cwd=cwd),
                     lambda p: git("show", f"{head}:{p}", cwd=cwd),
                     lambda p: git("show", f"{base}:{p}", cwd=cwd),
                     git("log", "--format=%B", f"{base}..{head}", cwd=cwd))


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
    """Find the open Dependabot PR at `head` and post STATUS on it; a stale head, another
    author's PR or a PR from a fork gets no status at all (pr_refusal)."""
    pulls = [p for p in json.loads(gh("api", f"repos/{repo}/commits/{head}/pulls"))
             if p.get("state") == "open"]
    pr = next((p for p in pulls if pr_refusal(p, repo, head) is None), None)
    if pr is None:
        refused = [pr_refusal(p, repo, head) for p in pulls]
        print(f"No open Dependabot PR of {repo} whose head is {head[:12]}: nothing to do."
              + "".join(f"\n  - {r}" for r in refused))
        return 0
    state, text = decide(eligible(f"origin/{pr['base']['ref']}", head), check_runs(repo, head))
    gh("api", "-X", "POST", f"repos/{repo}/statuses/{head}", "-f", f"state={state}",
       "-f", f"context={STATUS}", "-f", f"description={text}")
    print(f"PR #{pr['number']}: {state}: {text}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "eligible":
        try:
            refusal = pr_refusal(event_pr(), os.environ.get("GITHUB_REPOSITORY", ""), argv[2])
            reasons = [refusal] if refusal else eligible(argv[1], argv[2])
        except Exception as error:  # noqa: BLE001 - a crash is never "eligible"
            reasons = [f"the gate failed: {type(error).__name__}: {str(error)[:200]}"]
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
