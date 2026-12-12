"""Review gate for Dependabot PRs (AGENTS.md "Review gate", docs/SECURITY.md "Dependabot").

A PR opened by dependabot[bot] needs no reviews/<branch>.md when:
  - every commit in base..head is authored by dependabot[bot] (a person's push: normal gate);
  - it only modifies dependency lines: package.json version strings, pyproject.toml requirement
    strings, `image:` lines in docker-compose files, `uses:` lines in .github/workflows, and
    package-lock.json, where every package must resolve to https://registry.npmjs.org/<its
    own name>/ with a sha512 integrity (no lockfile injection), and pnpm-lock.yaml under the
    same guarantees (scripts/pnpm_gate.py); no added/deleted/renamed file;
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

sys.path.insert(0, str(Path(__file__).resolve().parent))    # pnpm_gate.py beside this file

BOT = "dependabot[bot]"
BOT_EMAIL = "49699333+dependabot[bot]@users.noreply.github.com"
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


def _packages(text: str) -> dict | None:
    try:
        packages = json.loads(text).get("packages")
    except (ValueError, AttributeError):
        return None
    return packages if isinstance(packages, dict) else None


def _registry_problem(key: str, entry: dict, base: dict) -> str | None:
    """The full check of one lockfile entry: npm registry under its path's name, sha512."""
    name = key.rsplit("node_modules/", 1)[-1]
    alias = entry.get("name")
    if alias and alias != name:
        if (base.get(key) or {}).get("name") != alias:
            return f"{key}: new alias to {alias}"
        name = alias
    resolved, integrity = entry.get("resolved", ""), entry.get("integrity", "")
    if not resolved.startswith(f"{REGISTRY}{name}/-/"):
        return f"{key}: resolved {resolved or '(none)'} is not {REGISTRY}{name}/"
    if not integrity.startswith("sha512-"):
        return f"{key}: no sha512 integrity"
    return None


def _bundle_problem(key: str, packages: dict, base: dict) -> str | None:
    """A bundled entry (`inBundle`, no `resolved`) ships inside its bundler's tarball, so it
    has no URL or hash of its own (npm's design). It passes when the bundler, the nearest
    package above it that is not itself bundled, declares bundleDependencies and passes the
    full check; that tarball's sha512 covers everything inside it."""
    parent = key
    while "/node_modules/" in parent:
        parent = parent.rsplit("/node_modules/", 1)[0]
        entry = packages.get(parent)
        if entry is None:
            return f"{key}: bundled, but {parent} is not in the lockfile"
        if not entry.get("inBundle"):
            if not (entry.get("bundleDependencies") or entry.get("bundledDependencies")):
                return f"{key}: bundled, but {parent} declares no bundleDependencies"
            problem = _registry_problem(parent, entry, base)
            return f"{key}: bundled in {parent}, which fails: {problem}" if problem else None
    return f"{key}: bundled, but no package above it bundles it"


def lockfile_problems(text: str, base_text: str = "") -> list[str]:
    """Every package of an npm lockfile (v2/v3) comes from the npm registry under the name of
    its `node_modules/` path, with a sha512 integrity. An alias (`name` other than the path)
    passes only if the base lockfile already had the same alias at the same path. A bundled
    package without its own URL passes through its bundler (_bundle_problem). Anything else
    (git, file:, a tarball URL, another registry, a link, a missing hash) is refused."""
    packages = _packages(text)
    if packages is None:
        return ["not a JSON lockfile with a `packages` map (lockfileVersion 2 or 3 expected)"]
    base = _packages(base_text) or {}
    problems = []
    for key, entry in packages.items():
        if key == "":
            continue                                     # the project itself
        bundled = (entry.get("inBundle") is True and not entry.get("link")
                   and "resolved" not in entry and "integrity" not in entry)
        problem = (_bundle_problem(key, packages, base) if bundled
                   else _registry_problem(key, entry, base))
        if problem:
            problems.append(problem)
    return problems


def pnpm_problems(path: str, content_of: Callable[[str], str], base_of: Callable[[str], str],
                  messages: str) -> list[str]:
    """The pnpm-lock.yaml rules (scripts/pnpm_gate.py), loaded only when a pnpm lockfile
    changed. Rules that cannot be loaded (a copy of this file without them) are a refusal."""
    try:
        import pnpm_gate
    except Exception as error:  # noqa: BLE001 - any load failure means "not eligible"
        return [f"the pnpm lockfile rules could not be loaded ({type(error).__name__})"]
    return pnpm_gate.lock_problems(path, content_of, base_of, messages)


def offending(status: Iterable[tuple[str, str]], patch_of: Callable[[str], str],
              content_of: Callable[[str], str],
              base_of: Callable[[str], str] = lambda _: "", messages: str = "") -> list[str]:
    """Why the change is not dependency-only (empty: it is). `status` = (code, path) pairs;
    `patch_of(path)` = its diff, `content_of` / `base_of` = the file at the head / base,
    `messages` = the commit messages (pnpm: the versions Dependabot announces)."""
    reasons: list[str] = []
    for code, path in status:
        allowed, rule = rule_for(path)
        if code != "M":
            reasons.append(f"{path}: {code} (only modified files are allowed)")
        elif not allowed:
            reasons.append(f"{path}: not a dependency file")
        elif rule is None:
            problems = (pnpm_problems(path, content_of, base_of, messages)
                        if path.endswith("pnpm-lock.yaml")
                        else lockfile_problems(content_of(path), base_of(path)))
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
    catches a person's push to the branch; the PR author login (GitHub API) is the real check."""
    names = list(authors)
    return bool(names) and all(name == f"{BOT} <{BOT_EMAIL}>" for name in names)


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
        try:
            reasons = eligible(argv[1], argv[2])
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
