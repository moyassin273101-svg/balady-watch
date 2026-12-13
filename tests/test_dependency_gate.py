"""scripts/dependency_gate.py (rule 11): a new direct dependency needs its vetting in the PR body."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dependency_gate as gate  # noqa: E402

PYPROJECT = """[project]
dependencies = ["fastapi>=0.165,<0.166", "psycopg[binary]>=3.2", "Python_Dotenv>=1.0"]
[project.optional-dependencies]
dev = ["pytest>=8"]
"""
VETTED = """## Summary
x
## New dependency
- Package(s): left-pad 1.3.0 (npm), Requests 2.32 (pip)
- [x] Maintained
- [X] License compatible
## MCP verification
- [ ] Context7
"""


def test_python_and_npm_names_are_normalized() -> None:
    assert gate.python_deps(PYPROJECT) == {"fastapi", "psycopg", "python-dotenv", "pytest"}
    pkg = json.dumps({"dependencies": {"React": "19"}, "devDependencies": {"@types/node": "1"}})
    assert gate.npm_deps(pkg) == {"react", "@types/node"}
    assert gate.python_deps(None) == gate.npm_deps(None) == set()


def test_a_version_bump_is_not_new(monkeypatch: pytest.MonkeyPatch) -> None:
    files = {("base", "pyproject.toml"): PYPROJECT,
             ("head", "pyproject.toml"): PYPROJECT.replace(">=8", ">=9")
             .replace('"pytest>=9"', '"pytest>=9", "requests>=2"'),
             ("base", "web/package.json"): '{"dependencies": {"react": "18"}}',
             ("head", "web/package.json"): '{"dependencies": {"react": "19", "left-pad": "1"}}'}
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    assert gate.added("base", "head") == ["npm:left-pad", "pip:requests"]


PACKAGE = '{"dependencies": {"react": "19"}, "devDependencies": {"vitest": "3"}}'
PNPM_LOCK = """lockfileVersion: '9.0'

importers:

  .:
    dependencies:
      react:
        specifier: ^19
        version: 19.0.0
    devDependencies:
      vitest:
        specifier: ^3
        version: 3.0.0

packages:

  react@19.0.0:
    resolution: {integrity: sha512-x}

  vitest@3.0.0:
    resolution: {integrity: sha512-y}

snapshots:

  react@19.0.0: {}

  vitest@3.0.0: {}
"""
LEFT_PAD = "      left-pad:\n        specifier: ^1\n        version: 1.3.0\n"


def _switch(monkeypatch: pytest.MonkeyPatch, head_package: str, head_lock: str) -> list[str]:
    """npm -> pnpm: package-lock.json deleted, web/pnpm-lock.yaml new in the head."""
    files = {("base", "web/package.json"): PACKAGE,
             ("base", "web/package-lock.json"): '{"lockfileVersion": 3}',
             ("head", "web/package.json"): head_package,
             ("head", "web/pnpm-lock.yaml"): head_lock}
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    return gate.added("base", "head")


def test_a_lockfile_type_switch_with_the_same_direct_deps_is_not_new(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert _switch(monkeypatch, PACKAGE, PNPM_LOCK) == []
    files = {("base", "web/package.json"): PACKAGE, ("base", "web/pnpm-lock.yaml"): PNPM_LOCK,
             ("head", "web/package.json"): PACKAGE}  # and back: pnpm -> npm
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    assert gate.added("base", "head") == []


def test_a_new_direct_dep_during_a_lockfile_switch_still_needs_vetting(
        monkeypatch: pytest.MonkeyPatch) -> None:
    package = PACKAGE.replace('"react": "19"', '"react": "19", "left-pad": "1"')
    lock = PNPM_LOCK.replace("    devDependencies:", LEFT_PAD + "    devDependencies:")
    assert _switch(monkeypatch, package, lock) == ["npm:left-pad"]
    # in package.json only, or in the lockfile's importers only: still new
    assert _switch(monkeypatch, package, PNPM_LOCK) == ["npm:left-pad"]
    assert _switch(monkeypatch, PACKAGE, lock) == ["npm:left-pad"]


def test_a_new_direct_dep_in_an_existing_pnpm_lockfile_is_new(
        monkeypatch: pytest.MonkeyPatch) -> None:
    lock = PNPM_LOCK.replace("    devDependencies:", LEFT_PAD + "    devDependencies:")
    files = {("base", "web/package.json"): PACKAGE, ("base", "web/pnpm-lock.yaml"): PNPM_LOCK,
             ("head", "web/package.json"): PACKAGE, ("head", "web/pnpm-lock.yaml"): lock}
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    assert gate.added("base", "head") == ["npm:left-pad"]


def test_a_package_one_project_has_is_still_new_in_another_project(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The root pnpm-lock.yaml is compared with its own base copy: vitest is web's direct
    dependency already, but new for the root lockfile's project."""
    root = PNPM_LOCK.replace("    devDependencies:\n      vitest:\n        specifier: ^3\n"
                             "        version: 3.0.0\n", "")
    assert gate.pnpm_deps(root) == {"react"}
    files = {("base", "web/package.json"): PACKAGE, ("base", "pnpm-lock.yaml"): root,
             ("head", "web/package.json"): PACKAGE, ("head", "pnpm-lock.yaml"): PNPM_LOCK}
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    assert gate.added("base", "head") == ["npm:vitest"]
    del files[("base", "pnpm-lock.yaml")]            # the root lockfile is new: a switch
    assert gate.added("base", "head") == []


def test_a_new_transitive_only_entry_is_not_new(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unchanged behavior: a package only under `packages`/`snapshots` (nobody's direct
    dependency) needs no vetting, with or without a lockfile switch (pip-audit / npm audit
    and the Dependabot gate's lockfile rules cover it)."""
    lock = PNPM_LOCK.replace("snapshots:", "  loose-envify@1.4.0:\n    resolution: "
                             "{integrity: sha512-z}\n\nsnapshots:") + "\n  loose-envify@1.4.0: {}\n"
    assert "loose-envify" in lock
    assert _switch(monkeypatch, PACKAGE, lock) == []
    files = {("base", "web/package.json"): PACKAGE, ("base", "web/pnpm-lock.yaml"): PNPM_LOCK,
             ("head", "web/package.json"): PACKAGE, ("head", "web/pnpm-lock.yaml"): lock}
    monkeypatch.setattr(gate, "_show", lambda rev, path: files.get((rev, path)))
    assert gate.added("base", "head") == []


def test_nothing_new_needs_nothing() -> None:
    assert gate.problems([], "") == []


def test_a_new_dependency_without_the_section_fails() -> None:
    [p] = gate.problems(["pip:requests"], "## Summary\nadds requests")
    assert "no '## New dependency' section" in p


def test_vetted_dependencies_pass_and_unticked_boxes_outside_do_not_count() -> None:
    assert gate.problems(["npm:left-pad", "pip:requests"], VETTED) == []


def test_each_new_package_must_be_named_and_every_box_ticked() -> None:
    found = gate.problems(["pip:requests", "pip:httpx"], VETTED.replace("[X]", "[ ]"))
    assert any("pip:httpx is not named" in p for p in found)
    assert any("unticked" in p for p in found)
    assert not any("requests is not named" in p for p in found)


def test_a_name_only_in_prose_or_a_comment_does_not_count() -> None:
    body = VETTED.replace("- [x] Maintained", "- [x] Maintained: like httpx <!-- version -->")
    assert any("pip:httpx is not named" in p for p in gate.problems(["pip:httpx"], body))
    assert any("pip:version is not named" in p for p in gate.problems(["pip:version"], body))


def test_a_name_inside_another_name_does_not_count() -> None:
    body = VETTED.replace("left-pad", "left-pad-extra")
    assert any("npm:left-pad is not named" in p for p in gate.problems(["npm:left-pad"], body))


def test_the_template_section_passes_the_gate_only_when_filled() -> None:
    template = (Path(__file__).resolve().parents[1] / ".github/pull_request_template.md") \
        .read_text(encoding="utf-8")
    assert gate.section(template).strip()
    assert any("unticked" in p for p in gate.problems(["pip:requests"], template))


def test_main_exit_codes(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(gate, "added", lambda b, h: ["pip:requests"])
    monkeypatch.setattr(gate, "npm_lockfiles", lambda rev: [])
    monkeypatch.setenv("PR_BODY", "no section")
    assert gate.main(["x", "b", "h"]) == 1
    assert "::error::" in capsys.readouterr().out
    monkeypatch.setenv("PR_BODY", VETTED)
    assert gate.main(["x", "b", "h"]) == 0
    assert gate.main(["x"]) == 2


def test_a_package_lock_json_in_the_tree_fails_the_check(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, tmp_path: Path) -> None:
    """web/ uses pnpm and nothing vets an npm lockfile: one that reappears is never accepted
    silently, even with no new dependency and a vetted body."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], cwd=tmp_path, capture_output=True, text=True,
                              check=True).stdout.strip()
    git("init", "-q")
    (tmp_path / "web").mkdir()
    (tmp_path / "web/pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (tmp_path / "web/package-lock.json").write_text("{}")
    (tmp_path / "Package-Lock.json").write_text("{}")
    (tmp_path / "caf\u00e9").mkdir()
    (tmp_path / "caf\u00e9/package-lock.json").write_text("{}")         # git quotes such a path
    git("add", ".")
    git("commit", "-qm", "npm lockfile")
    head = git("rev-parse", "HEAD")
    monkeypatch.chdir(tmp_path)
    assert gate.npm_lockfiles(base) == []
    assert gate.npm_lockfiles(head) == ["Package-Lock.json", "caf\u00e9/package-lock.json",
                                        "web/package-lock.json"]
    monkeypatch.setenv("PR_BODY", VETTED)
    assert gate.main(["x", base, base]) == 0
    assert gate.main(["x", base, head]) == 1
    out = capsys.readouterr().out
    assert "::error::web/package-lock.json: an npm lockfile is not accepted" in out


def test_this_repository_has_no_npm_lockfile() -> None:
    tracked = subprocess.run(["git", "ls-files"], cwd=Path(__file__).resolve().parents[1],
                             capture_output=True, text=True, check=True).stdout.splitlines()
    assert [p for p in tracked if p.rsplit("/", 1)[-1].lower() == "package-lock.json"] == []
