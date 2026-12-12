"""package-lock.json rules of the Dependabot gate (scripts/dependabot_gate.py): every package
comes from the npm registry under its own name, with a sha512 integrity (no lockfile
injection). The pnpm-lock.yaml rules are in pnpm_gate.py / pnpm_lock.py."""

from __future__ import annotations

import json

REGISTRY = "https://registry.npmjs.org/"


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
