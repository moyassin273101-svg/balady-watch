"""pnpm-lock.yaml in the Dependabot gate: the package-lock.json guarantees, for pnpm."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import dependabot_gate as dg
from scripts import dependency_gate, pnpm_gate, pnpm_lock

ROOT = Path(__file__).resolve().parents[1]
SHA = "sha512-" + "A" * 86 + "=="
OTHER = "sha512-" + "B" * 86 + "=="
MANIFEST = json.dumps({"packageManager": "pnpm@10.12.1", "pnpm": {"onlyBuiltDependencies": ["esbuild"]}})
SAID = "Bumps [next](https://github.com/vercel/next.js) from 15.1.0 to 15.1.2.\n"


def _lock(next_version: str = "15.1.0", packages: str = "", importer: str = "",
          snapshot: str = "", top: str = "", version: str = "'9.0'") -> str:
    return f"""lockfileVersion: {version}

settings:
  autoInstallPeers: true
{top}
importers:

  .:
    dependencies:
      next:
        specifier: ^15.1.0
        version: {next_version}(react@19.0.0)
      react:
        specifier: 19.0.0
        version: 19.0.0
{importer}
packages:

  '@swc/helpers@0.5.15':
    resolution: {{integrity: {SHA}}}

  next@{next_version}:
    resolution: {{integrity: {SHA}}}
    engines: {{node: '^18.18.0 || >=20.0.0', npm: '>=8'}}
    hasBin: true

  react@19.0.0:
    resolution: {{integrity: {SHA}}}
    cpu: [x64, arm64]
{packages}
snapshots:

  '@swc/helpers@0.5.15': {{}}

  next@{next_version}(react@19.0.0):
    dependencies:
      '@swc/helpers': 0.5.15
      react: 19.0.0

  react@19.0.0: {{}}
{snapshot}"""


def _problems(head: str, base: str | None = None, messages: str = SAID,
              files: dict[str, str] | None = None) -> list[str]:
    tree = {"web/pnpm-lock.yaml": head, "web/package.json": MANIFEST, **(files or {})}

    def content_of(path: str) -> str:
        if path not in tree:
            raise subprocess.CalledProcessError(128, "git show")
        return tree[path]
    return pnpm_gate.lock_problems("web/pnpm-lock.yaml", content_of,
                                   lambda _: _lock() if base is None else base, messages)


def test_the_real_lockfile_and_settings_pass() -> None:
    """web/pnpm-lock.yaml with web/package.json, web/pnpm-workspace.yaml and any .npmrc, as a
    Dependabot PR that changes nothing would be read."""
    def content_of(path: str) -> str:
        return (ROOT / path).read_text(encoding="utf-8")
    assert pnpm_gate.lock_problems("web/pnpm-lock.yaml", content_of, content_of) == []


def test_a_registry_bump_passes() -> None:
    assert _problems(_lock("15.1.2")) == []
    assert dg.rule_for("web/pnpm-lock.yaml") == (True, None)
    assert dg.rule_for("pnpm-lock.yaml") == (True, None)
    assert dg.rule_for("web/pnpm-workspace.yaml") == (False, None)
    assert dg.rule_for("web/.npmrc") == (False, None)


@pytest.mark.parametrize(("packages", "why"), [
    ("  evil@https://codeload.github.com/x/evil/tar.gz/abc:\n"
     "    resolution: {tarball: https://codeload.github.com/x/evil/tar.gz/abc}\n    version: 1.0.0\n",
     "not a registry package"),
    ("  evil@file:../evil:\n    resolution: {directory: ../evil, type: directory}\n", "not a registry package"),
    (f"  evil@work:1.0.0:\n    resolution: {{integrity: {SHA}}}\n", "not a registry package"),
    (f"  node@runtime:22.0.0:\n    resolution: {{integrity: {SHA}}}\n", "not a registry package"),
    (f"  evil@1.0.0:\n    resolution: {{integrity: {SHA}, tarball: https://evil.example/e.tgz}}\n",
     "resolution has integrity, tarball"),
    ("  evil@1.0.0:\n    resolution: {commit: abc, repo: https://github.com/x/evil.git, type: git}\n",
     "resolution has commit, repo, type"),
    ("  evil@1.0.0:\n    hasBin: true\n", "resolution has nothing"),
    ("  evil@1.0.0:\n    resolution: {integrity: sha1-2jmj7l5rSw0yVb/vlWAYkK/YBwk=}\n", "no sha512 integrity"),
    ("  evil@1.0.0:\n    resolution: {integrity: sha512-short}\n", "no sha512 integrity"),
])
def test_a_package_from_anywhere_but_the_registry_is_refused(packages: str, why: str) -> None:
    found = _problems(_lock("15.1.2", packages=packages))
    assert len(found) == 1 and why in found[0], found


def test_the_hash_of_an_existing_package_cannot_change() -> None:
    found = _problems(_lock("15.1.2").replace(f"react@19.0.0:\n    resolution: {{integrity: {SHA}}}",
                                              f"react@19.0.0:\n    resolution: {{integrity: {OTHER}}}"))
    assert found == ["react@19.0.0: the integrity of an existing package changed"]


@pytest.mark.parametrize(("importer", "why"), [
    ("      lib:\n        specifier: link:../lib\n        version: link:../lib\n", "is not a version range"),
    ("      lib:\n        specifier: ^1.0.0\n        version: link:../lib\n", "is not a registry version"),
    ("      lib:\n        specifier: ^1.0.0\n        version: file:../lib\n", "is not a registry version"),
    ("      lib:\n        specifier: github:x/lib\n        version: 1.0.0\n", "is not a version range"),
    ("      lib:\n        specifier: npm:react@19.0.0\n        version: react@19.0.0\n", "is not a version range"),
    ("      lib:\n        specifier: ^1.0.0\n        version: react@19.0.0\n", "is not a registry version"),
    ("      lib:\n        specifier: ^1.0.0\n        version: 1.0.0\n", "lib@1.0.0 is not in packages"),
])
def test_a_direct_dependency_outside_the_registry_is_refused(importer: str, why: str) -> None:
    found = _problems(_lock("15.1.2", importer=importer))
    assert any(why in p for p in found), found
    assert any("adds or removes lib" in p for p in found), found


@pytest.mark.parametrize(("snapshot", "why"), [
    ("\n  ghost@1.0.0: {}\n", "snapshots ghost@1.0.0: not in packages"),
    ("\n  react@19.0.0(x@1.0.0):\n    dependencies:\n      evil: link:../evil\n", "evil -> link:../evil"),
    ("\n  react@19.0.0(x@1.0.0):\n    optionalDependencies:\n      evil: 6.6.6\n", "evil -> 6.6.6"),
])
def test_a_snapshot_pointing_outside_packages_is_refused(snapshot: str, why: str) -> None:
    assert any(why in p for p in _problems(_lock("15.1.2", snapshot=snapshot)))


def test_a_transitive_alias_to_a_registry_package_passes() -> None:
    snapshot = "\n  react@19.0.0(x@1.0.0):\n    dependencies:\n      helpers-cjs: '@swc/helpers@0.5.15'\n"
    assert _problems(_lock("15.1.2", snapshot=snapshot)) == []


@pytest.mark.parametrize(("top", "why"), [
    ("overrides:\n  react: 18.0.0\n", "changes overrides"),
    ("patchedDependencies:\n  react@19.0.0: abc\n", "changes patchedDependencies"),
    ("pnpmfileChecksum: sha256-abc\n", "changes pnpmfileChecksum"),
    ("catalogs:\n  default:\n    react:\n      specifier: 19.0.0\n      version: 19.0.0\n", "changes catalogs"),
])
def test_only_versions_change(top: str, why: str) -> None:
    assert why in _problems(_lock("15.1.2", top=top))
    assert "changes settings" in _problems(_lock("15.1.2").replace("autoInstallPeers: true",
                                                                  "autoInstallPeers: false"))
    assert any("lockfileVersion 6.0" in p for p in _problems(_lock("15.1.2", version="'6.0'"),
                                                             base=_lock(version="'6.0'")))


@pytest.mark.parametrize("messages", [
    "", "Bumps [next](https://x) from 15.1.0 to 15.1.3.\n", "Updates `react` from 15.1.0 to 15.1.2\n",
    "we say: Updates `next` from 15.1.0 to 15.1.2 here\n",
])
def test_a_direct_version_dependabot_did_not_announce_is_refused(messages: str) -> None:
    assert _problems(_lock("15.1.2"), messages=messages) == [
        "importers . next: 15.1.2 is not the version Dependabot's commit message announces"]


def test_the_grouped_message_form_announces_too() -> None:
    assert _problems(_lock("15.1.2"), messages="Updates `next` from 15.1.0 to 15.1.2\n") == []


@pytest.mark.parametrize(("files", "why"), [
    ({"web/.npmrc": "registry=https://evil.example/\n"}, "web/.npmrc names another registry"),
    ({".npmrc": "@acme:registry=https://npm.acme.example/\n"}, ".npmrc names another registry"),
    ({"web/pnpm-workspace.yaml": "namedRegistries:\n  work: https://npm.acme.example/\n"},
     "web/pnpm-workspace.yaml names another registry"),
    ({"pnpm-workspace.yaml": "registries:\n  default: https://registry.npmjs.org/\n  '@acme': https://a.example/\n"},
     "pnpm-workspace.yaml names another registry: https://a.example/"),
    ({"web/pnpm-workspace.yaml": "registry: [https://x\n"}, "names another registry: (unreadable"),
    ({"pnpm-workspace.yaml": "dangerouslyAllowAllBuilds: true\n"}, "allows every dependency build script"),
    ({"web/.npmrc": "dangerously-allow-all-builds=true\n"}, "allows every dependency build script"),
    ({"web/package.json": json.dumps({"packageManager": "pnpm@9.15.0"})}, "is not pnpm 10 or later"),
    ({"web/package.json": json.dumps({"name": "web"})}, "is not pnpm 10 or later"),
    ({"web/package.json": json.dumps({"packageManager": "npm@11.0.0"})}, "is not pnpm 10 or later"),
    ({"web/package.json": json.dumps({"packageManager": "pnpm@10.1.0",
                                      "pnpm": {"dangerouslyAllowAllBuilds": True}})},
     "allows every dependency build script"),
    ({"web/package.json": "{"}, "web/package.json is not readable"),
])
def test_the_registry_and_build_script_settings_are_checked(files: dict[str, str], why: str) -> None:
    found = _problems(_lock("15.1.2"), files=files)
    assert len(found) == 1 and why in found[0], found


def test_the_npm_registry_named_in_the_settings_passes() -> None:
    assert _problems(_lock("15.1.2"), files={"web/.npmrc": "registry=https://registry.npmjs.org/\n"}) == []


def test_the_build_allow_list_cannot_change_in_a_dependabot_pr() -> None:
    """Lifecycle scripts: pnpm 10+ runs only the allowed packages' scripts; the list is not a
    version line of package.json and pnpm-workspace.yaml is not a dependency file."""
    patch = '--- a/x\n+++ b/x\n@@ -1 +1 @@\n+      "evil-postinstall",\n'
    assert "not a dependency line" in dg.offending([("M", "web/package.json")], lambda _: patch,
                                                   lambda _: "")[0]
    assert dg.offending([("M", "web/pnpm-workspace.yaml")], lambda _: "", lambda _: "") == [
        "web/pnpm-workspace.yaml: not a dependency file"]


@pytest.mark.parametrize("text", [
    "not: [yaml", "lockfileVersion: '9.0'\n", "a: 1\na: 2\n", "packages:\n\tx: 1\n",
    "packages:\n  x: &anchor 1\n", "packages:\n  x: {a: 1,\n    b: 2}\n", "- a\n- b\n",
    "importers:\n  .:\n    x: {a: 1, a: 2}\n",
])
def test_an_unreadable_lockfile_is_refused(text: str) -> None:
    found = _problems(text)
    assert len(found) == 1 and "not a pnpm lockfile" in found[0], found


def test_the_reader_keeps_the_shapes_pnpm_writes() -> None:
    lock = pnpm_lock.parse(_lock(top="overrides:\n  'a@1>b': 2.0.0\nignoredOptionalDependencies:\n  - fsevents\n")
                           + "\n  x@https://h/p.tgz:\n    deprecated: |-\n      gone: use y\n      really\n")
    assert lock["lockfileVersion"] == "9.0"
    assert lock["overrides"] == {"a@1>b": "2.0.0"}
    assert lock["ignoredOptionalDependencies"] == ["fsevents"]
    assert lock["packages"]["next@15.1.0"]["engines"] == {"node": "^18.18.0 || >=20.0.0", "npm": ">=8"}
    assert lock["packages"]["react@19.0.0"]["cpu"] == ["x64", "arm64"]
    assert lock["snapshots"]["x@https://h/p.tgz"]["deprecated"] == "gone: use y\nreally"
    assert lock["snapshots"]["next@15.1.0(react@19.0.0)"]["dependencies"]["@swc/helpers"] == "0.5.15"


def _git(repo: Path, *args: str, author: str = dg.BOT) -> str:
    email = dg.BOT_EMAIL if author == dg.BOT else "someone@example.invalid"
    return subprocess.run(["git", "-c", f"user.name={author}", "-c", f"user.email={email}", *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def test_eligible_on_a_real_repo_with_both_lockfiles(tmp_path: Path) -> None:
    """Through git: the pnpm lockfile is judged with the commit message, the npm one as before."""
    web = tmp_path / "web"
    web.mkdir()
    _git(tmp_path, "init", "-q", "-b", "main")
    (web / "package.json").write_text(MANIFEST)
    (web / "pnpm-lock.yaml").write_text(_lock())
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "base", author="Owner")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (web / "pnpm-lock.yaml").write_text(_lock("15.1.2"))
    _git(tmp_path, "commit", "-qam", "bump next\n\n" + SAID)
    assert dg.eligible(base, _git(tmp_path, "rev-parse", "HEAD"), cwd=tmp_path) == []

    _git(tmp_path, "commit", "-q", "--amend", "-m", "bump something")
    assert "is not the version Dependabot's commit message announces" in dg.eligible(
        base, _git(tmp_path, "rev-parse", "HEAD"), cwd=tmp_path)[0]


def test_the_vetting_gate_sees_a_new_direct_dependency_in_the_pnpm_lockfile() -> None:
    new = _lock(importer="      '@scope/Left-Pad':\n        specifier: ^1.0.0\n        version: 1.0.0\n")
    assert dependency_gate.pnpm_deps(_lock()) == {"next", "react"}
    assert dependency_gate.pnpm_deps(new) - dependency_gate.pnpm_deps(_lock()) == {"@scope/left-pad"}
    assert dependency_gate.pnpm_deps(None) == set()
    assert dependency_gate.pnpm_deps(_lock(top="catalogs:\n  default:\n    x:\n      specifier: 1\n")) == {
        "next", "react"}


def test_a_gate_without_its_pnpm_modules_is_not_eligible(tmp_path: Path) -> None:
    """CI runs the base branch's copy from a temp dir: without pnpm_gate.py / pnpm_lock.py
    beside it, a pnpm lockfile change is "not eligible" (exit 3), never a crash or a pass."""
    gate, repo = tmp_path / "gate", tmp_path / "repo"
    gate.mkdir()
    repo.mkdir()
    shutil.copy(ROOT / "scripts/dependabot_gate.py", gate)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "package.json").write_text(MANIFEST)
    (repo / "pnpm-lock.yaml").write_text(_lock())
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base", author="Owner")
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "pnpm-lock.yaml").write_text(_lock("15.1.2"))
    _git(repo, "commit", "-qam", "bump next\n\n" + SAID)
    head = _git(repo, "rev-parse", "HEAD")
    event = tmp_path / "event.json"                  # the PR as GitHub reports it to the job
    event.write_text(json.dumps({"pull_request": {
        "user": {"login": dg.BOT, "type": "Bot"},
        "head": {"sha": head, "repo": {"full_name": "o/r"}}}}), encoding="utf-8")
    env = {**os.environ, "GITHUB_EVENT_PATH": str(event), "GITHUB_REPOSITORY": "o/r"}

    def run(*modules: str) -> subprocess.CompletedProcess:
        for name in ("pnpm_gate.py", "pnpm_lock.py"):
            (gate / name).unlink(missing_ok=True)
        for name in modules:
            shutil.copy(ROOT / "scripts" / name, gate)
        return subprocess.run([sys.executable, "-I", str(gate / "dependabot_gate.py"), "eligible",
                               base, head], cwd=repo, env=env, capture_output=True, text=True,
                              check=False)
    for modules in ((), ("pnpm_gate.py",)):
        result = run(*modules)
        assert result.returncode == 3, result.stderr
        assert "pnpm lockfile rules could not be loaded" in result.stdout
    assert run("pnpm_gate.py", "pnpm_lock.py").returncode == 0
    (gate / "pnpm_gate.py").write_text("def broken(:\n")
    (gate / "pnpm_gate.py").write_text("def broken(:\n")
    broken = subprocess.run([sys.executable, "-I", str(gate / "dependabot_gate.py"), "eligible",
                             base, head], cwd=repo, env=env, capture_output=True, text=True,
                              check=False)
    assert broken.returncode == 3 and "SyntaxError" in broken.stdout


def test_a_crash_of_the_gate_is_not_eligible(monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture) -> None:
    def crash(base: str, head: str) -> list[str]:
        raise RuntimeError("boom")
    monkeypatch.setattr(dg, "eligible", crash)
    monkeypatch.setattr(dg, "pr_refusal", lambda pr, repo, head: None)
    assert dg.main(["eligible", "b", "h"]) == 3
    assert "the gate failed: RuntimeError: boom" in capsys.readouterr().out
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert 'if [ "$code" -eq 0 ]; then echo "eligible=yes"' in ci
    assert ci.count("eligible=yes") == 1
