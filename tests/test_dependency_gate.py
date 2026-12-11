"""scripts/dependency_gate.py (rule 11): a new direct dependency needs its vetting in the PR body."""
import json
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
    monkeypatch.setenv("PR_BODY", "no section")
    assert gate.main(["x", "b", "h"]) == 1
    assert "::error::" in capsys.readouterr().out
    monkeypatch.setenv("PR_BODY", VETTED)
    assert gate.main(["x", "b", "h"]) == 0
    assert gate.main(["x"]) == 2
