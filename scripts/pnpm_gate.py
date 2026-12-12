"""pnpm-lock.yaml rules of the Dependabot gate (scripts/dependabot_gate.py; docs/SECURITY.md).

The same guarantees as for package-lock.json, in the terms of a pnpm lockfile (version 9):
  - every `packages` key is `<name>@<semver>`: no named registry, URL, git, `file:`, runtime or
    crate key; its `resolution` is `{integrity: sha512-…}` and nothing else (no tarball, git
    repo or directory), and the hash of a package the base already had does not change;
  - a version 9 lockfile has no tarball URL for a registry package: pnpm builds it from the
    configured registry, so `.npmrc` / `pnpm-workspace.yaml` beside the lockfile and at the
    repo root may only name https://registry.npmjs.org/ (the PR cannot change those files);
  - importers and snapshots only point at those packages (no `link:`, `file:` or URL; a direct
    alias only if the base had it), with plain version ranges as specifiers;
  - lifecycle scripts: the lockfile does not record them. pnpm 10+ runs a dependency's build
    script only when the project allows that package (`pnpm.onlyBuiltDependencies`,
    `allowBuilds`), so package.json must pin `packageManager: pnpm@>=10`, nothing may set
    `dangerouslyAllowAllBuilds`, and the PR cannot edit the allow list (not a version line);
  - settings, overrides, patched dependencies, catalogs and the set of direct dependencies do
    not change, and every changed direct version is the one Dependabot's commit announces.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))    # run as a script or from a temp dir
import pnpm_lock  # noqa: E402

Reader = Callable[[str], str]
REGISTRY = "https://registry.npmjs.org"
SEMVER = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")
NAME = re.compile(r"^(@[A-Za-z0-9._~-]+/)?[A-Za-z0-9._~-]+$")
INTEGRITY = re.compile(r"^sha512-[A-Za-z0-9+/]{86}==$")
RANGE = re.compile(r"^(\*|[\^~<>=\d][\w.+\-^~<>=| ]*)$")          # no protocol: no `:` or `/`
ANNOUNCED = re.compile(r"(?m)^(?:Bumps|Updates) [\[`]([^\]`]+)[\]`](?:\([^)]*\))? from \S+ to "
                       r"v?(\S+?)\.?\s*$")
FROZEN = ("settings", "overrides", "patchedDependencies", "catalogs", "pnpmfileChecksum",
          "packageExtensionsChecksum", "ignoredOptionalDependencies")
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies")


def _read(reader: Reader, path: str) -> str:
    try:
        return reader(path)
    except (subprocess.CalledProcessError, OSError):
        return ""


def _bare(ref: object) -> str:
    """A version or key without its peer/patch suffixes: `2.1.0(host@5.0.0)` -> `2.1.0`."""
    return str(ref).split("(", 1)[0]


def _maps(node: object, *keys: str) -> dict:
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, dict) else {}


def package_problems(lock: dict, base: dict) -> list[str]:
    """Every package is `<name>@<semver>` from the registry with a sha512 integrity only."""
    problems, before = [], _maps(base, "packages")
    for key, entry in _maps(lock, "packages").items():
        cut = key.find("@", 1)                              # a scope's own @ is at 0
        name, version = (key[:cut], key[cut + 1:]) if cut > 0 else (key, "")
        resolution = _maps(entry, "resolution")
        if not NAME.match(name) or not SEMVER.match(version):
            problems.append(f"{key}: not a registry package (<name>@<version> expected)")
        elif set(resolution) != {"integrity"}:
            problems.append(f"{key}: resolution has {', '.join(sorted(resolution)) or 'nothing'}"
                            " (only a registry integrity is allowed)")
        elif not INTEGRITY.match(str(resolution["integrity"])):
            problems.append(f"{key}: no sha512 integrity")
        elif key in before and _maps(before[key], "resolution").get("integrity") \
                != resolution["integrity"]:
            problems.append(f"{key}: the integrity of an existing package changed")
    return problems


def _direct(lock: dict) -> dict[tuple[str, str, str], dict]:
    """(project, section, name) -> {specifier, version} of every direct dependency."""
    return {(project, section, name): dep if isinstance(dep, dict) else {}
            for project, sections in _maps(lock, "importers").items()
            for section in SECTIONS for name, dep in _maps(sections, section).items()}


def reference_problems(lock: dict, base: dict) -> list[str]:
    """Importers and snapshots point only at `packages` entries."""
    packages, problems, before = _maps(lock, "packages"), [], _direct(base)
    for (project, section, name), dep in _direct(lock).items():
        where = f"importers {project} {name}"
        version, old = _bare(dep.get("version", "")), before.get((project, section, name), {})
        if not RANGE.match(str(dep.get("specifier", ""))):
            problems.append(f"{where}: specifier {dep.get('specifier')} is not a version range")
        if SEMVER.match(version):
            if f"{name}@{version}" not in packages:
                problems.append(f"{where}: {name}@{version} is not in packages")
        elif version not in packages or dep.get("version") != old.get("version"):
            problems.append(f"{where}: version {version or '(none)'} is not a registry version")
    for key, snapshot in _maps(lock, "snapshots").items():
        if _bare(key) not in packages:
            problems.append(f"snapshots {key}: not in packages")
        for section in ("dependencies", "optionalDependencies"):
            for name, ref in _maps(snapshot, section).items():
                target = _bare(ref)
                if f"{name}@{target}" not in packages and target not in packages:
                    problems.append(f"snapshots {key}: {name} -> {target} is not in packages")
    return problems


def change_problems(lock: dict, base: dict, messages: str) -> list[str]:
    """Nothing but versions changes, and each changed direct version was announced."""
    problems = [f"changes {key}" for key in FROZEN if lock.get(key) != base.get(key)]
    if lock.get("lockfileVersion") != "9.0":
        problems.append(f"lockfileVersion {lock.get('lockfileVersion')} (9.0 expected)")
    head, before = _direct(lock), _direct(base)
    for project, _, name in sorted(set(head) ^ set(before)):
        problems.append(f"importers {project}: adds or removes {name}")
    announced: dict[str, set[str]] = {}
    for name, version in ANNOUNCED.findall(messages):
        announced.setdefault(name, set()).add(version)
    for key in sorted(set(head) & set(before)):
        version = _bare(head[key].get("version", ""))
        if version != _bare(before[key].get("version", "")) \
                and version not in announced.get(key[2], set()):
            problems.append(f"importers {key[0]} {key[2]}: {version} is not the version "
                            "Dependabot's commit message announces")
    return problems


def _other_registry(name: str, text: str) -> str | None:
    """A registry in an .npmrc (`registry=`, `@scope:registry=`) or a pnpm-workspace.yaml
    (`registry`, `registries`, `namedRegistries`) that is not the npm registry."""
    if name.endswith(".yaml"):
        try:
            settings = pnpm_lock.parse(text)
        except pnpm_lock.LockError as error:
            return f"(unreadable: {error})"
        lines = [json.dumps(node) for key, node in settings.items() if "registr" in key.lower()]
    else:
        lines = [line for line in text.splitlines()
                 if "registr" in line.lower() and not line.lstrip().startswith(("#", ";"))]
    urls = [url for line in lines for url in re.findall(r"https?://[^\s'\",}\]]+", line)]
    return next((url for url in urls if url.rstrip("/") != REGISTRY), None)


def config_problems(path: str, content_of: Reader) -> list[str]:
    """The project's pnpm settings keep the two things the lockfile cannot show: the registry
    and that dependency build scripts stay off unless allowed by name."""
    folder, problems = str(PurePosixPath(path).parent), []
    folders = [""] if folder == "." else [f"{folder}/", ""]
    for name in (f"{f}{n}" for f in folders for n in (".npmrc", "pnpm-workspace.yaml")):
        text = _read(content_of, name)
        if (url := _other_registry(name, text)):
            problems.append(f"{name} names another registry: {url}")
        if re.search(r"(?im)^\s*dangerously-?allow-?all-?builds\s*[:=]\s*true", text):
            problems.append(f"{name} allows every dependency build script")
    manifest_path = f"{folders[0]}package.json"
    try:
        manifest = json.loads(_read(content_of, manifest_path) or "{}")
    except ValueError:
        manifest = None
    if not isinstance(manifest, dict):
        return [*problems, f"{manifest_path} is not readable"]
    manager = re.match(r"^pnpm@(\d+)\.", str(manifest.get("packageManager", "")))
    if not manager or int(manager.group(1)) < 10:
        problems.append(f"{manifest_path}: packageManager is not pnpm 10 or later (older pnpm "
                        "runs dependency lifecycle scripts)")
    if _maps(manifest, "pnpm").get("dangerouslyAllowAllBuilds"):
        problems.append(f"{manifest_path} allows every dependency build script")
    return problems


def lock_problems(path: str, content_of: Reader, base_of: Reader, messages: str = "") -> list[str]:
    """Why a modified pnpm-lock.yaml is not a plain Dependabot version bump (empty: it is)."""
    try:
        lock, base = pnpm_lock.parse(content_of(path)), pnpm_lock.parse(_read(base_of, path))
    except pnpm_lock.LockError as error:
        return [f"not a pnpm lockfile the gate can read: {error}"]
    if not _maps(lock, "packages") or not _maps(lock, "importers"):
        return ["not a pnpm lockfile with `importers` and `packages` (lockfileVersion 9 expected)"]
    return (package_problems(lock, base) + reference_problems(lock, base)
            + change_problems(lock, base, messages) + config_problems(path, content_of))
