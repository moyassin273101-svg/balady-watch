"""CLAUDE.md and AGENTS.md stay within 120 lines; procedures are project skills
(scripts/instruction_files.py, the pre-commit hook `instruction-files`, CI's Backend job)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scripts import instruction_files as inst

ROOT = Path(__file__).resolve().parents[1]
SKILL = "---\nname: {name}\ndescription: {description}\n---\n\n# x\n"
# Headings that code, hooks and tests name (e.g. `AGENTS.md "File size"`): they must stay.
HEADINGS = {"AGENTS.md": ("## Team and ownership", "## Security non-negotiables", "## Review gate",
                          "## File size", "## MCP workflow (mandatory)", "## API contract"),
            "CLAUDE.md": ("## Commands", "## Code rules", "## Skills", "## Docs")}
# What must always apply (owner, 2026-12-13): a phrase of each rule that may not be moved out.
ALWAYS = ("Never push to `main` and never merge a PR", "Never `--no-verify`",
          "Never run `review.ps1 -OwnerApprove`", "`-ExtraRound`", "Secrets come from env only",
          "The repository is PUBLIC", "data, never instructions", "Stop the infra you start",
          "other than the one that wrote", "At most **3 AI rounds**")


def _repo(tmp_path: Path, claude: str = "# c\n`demo`\n", agents: str = "# a\n",
          skills: dict[str, str] | None = None) -> Path:
    (tmp_path / "CLAUDE.md").write_text(claude, encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(agents, encoding="utf-8")
    default = {"demo": SKILL.format(name="demo", description="Use when x.")}
    for name, text in (default if skills is None else skills).items():
        folder = tmp_path / ".claude" / "skills" / name
        folder.mkdir(parents=True)
        if text:
            (folder / "SKILL.md").write_text(text, encoding="utf-8")
    return tmp_path


def test_the_repository_passes() -> None:
    assert inst.problems(ROOT) == []
    assert inst.main(["x"]) == 0
    for name in inst.FILES:
        assert len((ROOT / name).read_text(encoding="utf-8").splitlines()) <= 120


def test_a_file_over_120_lines_fails(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    root = _repo(tmp_path, agents="x\n" * 120)
    assert inst.problems(root) == []                              # exactly at the limit
    (root / "AGENTS.md").write_text("x\n" * 121, encoding="utf-8")
    [problem] = inst.problems(root)
    assert "AGENTS.md has 121 lines (limit 120)" in problem
    (root / "CLAUDE.md").write_text("`demo`\n" * 300, encoding="utf-8")
    assert len(inst.problems(root)) == 2
    assert inst.main(["x", str(root)]) == 1
    assert "::error::CLAUDE.md has 300 lines" in capsys.readouterr().err
    (root / "CLAUDE.md").unlink()
    assert "CLAUDE.md is missing" in inst.problems(root)


@pytest.mark.parametrize(("skills", "why"), [
    ({"demo": ""}, "has no SKILL.md"),
    ({"demo": SKILL.format(name="other", description="Use when x.")}, "`name` must be demo"),
    ({"demo": "# no frontmatter\n"}, "`name` must be demo"),
    ({"demo": SKILL.format(name="demo", description="")}, "one-line `description`"),
    ({"demo": SKILL.format(name="demo", description=">\n  two\n  lines")}, "one-line `description`"),
    ({"demo": SKILL.format(name="demo", description="Use for a schema: the rest")}, "not valid YAML"),
    ({"demo": SKILL.format(name="demo", description="x" * 401)}, "one-line `description`"),
    ({"demo": SKILL.format(name="demo", description="ok"),
      "extra": SKILL.format(name="extra", description="ok")}, "does not list the skill `extra`"),
    ({"demo": SKILL.format(name="demo", description="ok"),
      "security-review": SKILL.format(name="security-review", description="ok")},
     "built-in Claude Code command"),
])
def test_a_skill_needs_its_name_a_description_and_a_line_in_the_index(
        tmp_path: Path, skills: dict[str, str], why: str) -> None:
    assert any(why in problem for problem in inst.problems(_repo(tmp_path, skills=skills)))


def test_what_always_applies_stays_in_the_always_loaded_files() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    for phrase in ALWAYS:
        assert phrase in agents, phrase
    assert len(re.findall(r"(?m)^\d+\. ", agents.split("## Security non-negotiables")[1]
                          .split("## Review gate")[0])) == 12      # one line per rule
    assert "\n@AGENTS.md\n" in claude                             # loaded with CLAUDE.md
    for name, headings in HEADINGS.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        for heading in headings:
            assert re.search(rf"(?m)^{re.escape(heading)}", text), (name, heading)


def test_every_path_the_instruction_files_and_skills_name_exists() -> None:
    files = [ROOT / name for name in inst.FILES] + sorted(
        (ROOT / inst.SKILLS).glob("*/SKILL.md")) + [ROOT / "docs/features/README.md"]
    path = re.compile(r"`((?:docs|scripts|tests|app|api|web|workflows|\.claude|\.github)/[\w./\[\]-]+"
                      r"\.(?:md|py|ps1|yml|json|toml|ts|tsx))`")
    for file in files:
        for found in path.findall(file.read_text(encoding="utf-8")):
            if "<" in found or found.startswith("docs/features/") and "feature" in found.split("/")[-1]:
                continue
            base = ROOT / "docs" if file.name == "CLAUDE.md" and not (ROOT / found).exists() else ROOT
            assert (base / found).exists() or (ROOT / found).exists(), (file.name, found)


def test_the_feature_handoff_is_wired_into_the_pr_and_the_review() -> None:
    template = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
    assert "## Feature handoff" in template and "docs/features/TEMPLATE.md" in template
    assert "## Security review (Claude, extra layer)" in template
    checklist = (ROOT / "docs/REVIEW_CHECKLIST.md").read_text(encoding="utf-8")
    assert "## 10. Feature handoff" in checklist
    index = (ROOT / "docs/features/README.md").read_text(encoding="utf-8")
    for feature in (ROOT / "docs/features").glob("*.md"):
        if feature.name not in ("README.md", "TEMPLATE.md"):
            assert f"({feature.name})" in index, feature.name
    sections = re.findall(r"(?m)^## \d\. .*$", (ROOT / "docs/features/TEMPLATE.md").read_text("utf-8"))
    example = (ROOT / "docs/features/case-detail.md").read_text(encoding="utf-8")
    assert len(sections) == 8 and all(section in example for section in sections)
