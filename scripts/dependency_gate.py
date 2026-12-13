"""Rule 11 (AGENTS.md "Security non-negotiables"): vet a dependency before adding it.

A PR whose pyproject.toml, web/package.json or pnpm-lock.yaml (web/ or the repo root: the
direct dependencies of every project in its `importers`) gains a direct dependency must fill
the PR body's "## New dependency" section (docs/DEPENDENCIES.md): every new package named on its
"Package(s):" line(s) and every checklist box ticked. Other manifests (Dockerfiles, compose
images, GitHub Actions) are out of scope here: Dependabot and checkov/trivy cover them. A
version bump of an existing package is not a new dependency; transitive packages are covered
by pip-audit / pnpm audit (security.yml). Each manifest is compared with its own copy in the
base; a pnpm lockfile that is new in the PR (npm -> pnpm) is compared with the direct
packages the base already had, so a lockfile switch with the same direct dependencies adds
nothing.

A package-lock.json anywhere in the PR's tree fails the check: web/ uses pnpm, nothing
vets or audits an npm lockfile, so one that reappears is never accepted silently.

    dependency_gate.py <base_sha> <head_sha>     PR body in the PR_BODY environment variable

Exit 0: nothing new, or vetted. Exit 1: a new dependency without its vetting (listed), or
a package-lock.json in the tree.
Run from the base branch's copy in CI (.github/workflows/dependency-vetting.yml).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib

SECTION = "## New dependency"
_PACKAGES = re.compile(r"^\s*[-*]?\s*Packages?(?:\(s\))?:(.*)$", re.MULTILINE | re.IGNORECASE)
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _show(rev: str, path: str) -> str | None:
    result = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True,  # noqa: S603,S607
                            text=True, encoding="utf-8", check=False)
    return result.stdout if result.returncode == 0 else None


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def python_deps(text: str | None) -> set[str]:
    """Direct requirements of pyproject.toml: [project] dependencies and every extra."""
    if not text:
        return set()
    project = tomllib.loads(text).get("project", {})
    reqs = list(project.get("dependencies", []))
    for extra in project.get("optional-dependencies", {}).values():
        reqs.extend(extra)
    return {_normalize(m.group(1)) for r in reqs if (m := _NAME.match(r))}


def npm_deps(text: str | None) -> set[str]:
    """Direct packages of package.json (dependencies, devDependencies, optional, peer)."""
    if not text:
        return set()
    data = json.loads(text)
    return {name.lower() for key in ("dependencies", "devDependencies",
                                     "optionalDependencies", "peerDependencies")
            for name in data.get(key, {})}


def pnpm_deps(text: str | None) -> set[str]:
    """Direct packages of every project in a pnpm-lock.yaml: the names under `importers`
    that carry a `specifier` (read by indentation, no YAML library in CI)."""
    names: set[str] = set()
    inside = False
    lines = (text or "").splitlines()
    for line, following in zip(lines, lines[1:] + [""], strict=False):
        if line[:1] not in (" ", "", "#"):
            inside = line.startswith("importers:")
        elif inside and following.strip().startswith("specifier:"):
            names.add(line.strip().rstrip(":").strip("'\"").lower())
    return names


PNPM_LOCKS = ("web/pnpm-lock.yaml", "pnpm-lock.yaml")


def npm_direct(rev: str) -> set[str]:
    """Every direct npm package of a revision: web/package.json plus the importers of each
    pnpm-lock.yaml."""
    names = npm_deps(_show(rev, "web/package.json"))
    for lock in PNPM_LOCKS:
        names |= pnpm_deps(_show(rev, lock))
    return names


def added(base: str, head: str) -> list[str]:
    """New direct dependencies. Each manifest is compared with its own copy in the base. A
    pnpm lockfile the base does not have (npm -> pnpm) is compared with every direct package
    the base had, so the switch alone adds nothing and a package added with it is still new."""
    new = {f"pip:{n}" for n in python_deps(_show(head, "pyproject.toml"))
           - python_deps(_show(base, "pyproject.toml"))}
    new |= {f"npm:{n}" for n in npm_deps(_show(head, "web/package.json"))
            - npm_deps(_show(base, "web/package.json"))}
    for lock in PNPM_LOCKS:
        old = _show(base, lock)
        before = pnpm_deps(old) if old is not None else npm_direct(base)
        new |= {f"npm:{n}" for n in pnpm_deps(_show(head, lock)) - before}
    return sorted(new)


def npm_lockfiles(rev: str) -> list[str]:
    """Every package-lock.json tracked at a revision (there must be none: web/ uses pnpm)."""
    result = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", rev],  # noqa: S603,S607
                            capture_output=True, text=True, encoding="utf-8", check=True)
    return sorted(path for path in result.stdout.split("\0")       # -z: no quoted paths
                  if path.rsplit("/", 1)[-1].lower() == "package-lock.json")


def section(body: str) -> str:
    """The text of the "## New dependency" section (up to the next ## heading), without
    HTML comments (the template's hints)."""
    body = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
    start = body.find(SECTION)
    if start < 0:
        return ""
    rest = body[start + len(SECTION):]
    end = re.search(r"^## ", rest, re.MULTILINE)
    return rest[:end.start()] if end else rest


def problems(new: list[str], body: str) -> list[str]:
    if not new:
        return []
    text = section(body)
    if not text.strip():
        return [f"the PR adds {', '.join(new)} but its body has no '{SECTION}' section "
                "(docs/DEPENDENCIES.md)"]
    named = "\n".join(m.group(1) for m in _PACKAGES.finditer(text))
    found = []
    for dep in new:
        name = dep.split(":", 1)[1]
        if not re.search(rf"(?<![\w@/-]){re.escape(name)}(?![\w-])", named, re.IGNORECASE):
            found.append(f"{dep} is not named on a 'Package(s):' line of '{SECTION}'")
    if re.search(r"^\s*[-*] \[ \]", text, re.MULTILINE):
        found.append(f"'{SECTION}' has unticked checklist boxes")
    if not re.search(r"^\s*[-*] \[[xX]\]", text, re.MULTILINE):
        found.append(f"'{SECTION}' has no ticked checklist box")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    new = added(argv[1], argv[2])
    found = problems(new, os.environ.get("PR_BODY", ""))
    found += [f"{path}: an npm lockfile is not accepted (web/ uses pnpm: delete it and use "
              "`pnpm install`)" for path in npm_lockfiles(argv[2])]
    if not new:
        print("No new direct dependency.")
    for p in found:
        print(f"::error::{p}")
    if new and not found:
        print(f"New dependencies vetted in the PR body: {', '.join(new)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
