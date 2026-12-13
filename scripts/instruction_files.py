"""The always-loaded instruction files stay small (owner rule, 2026-12-13).

CLAUDE.md and AGENTS.md hold only what always applies, at most 120 lines each. Procedures
live in project skills (.claude/skills/<name>/SKILL.md), loaded when relevant: each needs a
`name` equal to its folder and a one-line `description`, and CLAUDE.md lists every skill.

    instruction_files.py [repo root]      exit 0: fine; 1: problems (listed)

Run by the pre-commit hook `instruction-files` and by CI's Backend job.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

MAX_LINES = 120
FILES = ("CLAUDE.md", "AGENTS.md")
SKILLS = ".claude/skills"
MAX_DESCRIPTION = 400
# Names of Claude Code's own commands: a project skill with one of them takes its place.
BUILT_IN = frozenset({"security-review", "code-review", "init", "simplify"})
_FIELD = re.compile(r"^(name|description):[ \t]*(.*)$", re.MULTILINE)


def frontmatter(text: str) -> dict[str, str]:
    """The `key: value` lines between the leading `---` lines of a SKILL.md."""
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    return {key: value.strip() for key, value in _FIELD.findall(text[4:end])} if end > 0 else {}


def size_problems(root: Path) -> list[str]:
    found = []
    for name in FILES:
        path = root / name
        if not path.is_file():
            found.append(f"{name} is missing")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > MAX_LINES:
            found.append(f"{name} has {lines} lines (limit {MAX_LINES}): move the procedure "
                         f"to a skill ({SKILLS}/<name>/SKILL.md) or the reference text to docs/")
    return found


def skill_problems(root: Path) -> list[str]:
    found = []
    index = (root / "CLAUDE.md").read_text(encoding="utf-8") if (root / "CLAUDE.md").is_file() else ""
    folders = sorted(p for p in (root / SKILLS).glob("*") if p.is_dir())
    for folder in folders:
        skill = folder / "SKILL.md"
        if not skill.is_file():
            found.append(f"{SKILLS}/{folder.name} has no SKILL.md")
            continue
        fields = frontmatter(skill.read_text(encoding="utf-8"))
        description = fields.get("description", "")
        if fields.get("name") != folder.name:
            found.append(f"{SKILLS}/{folder.name}/SKILL.md: `name` must be {folder.name}")
        if description in ("", ">", "|", ">-", "|-") or len(description) > MAX_DESCRIPTION:
            found.append(f"{SKILLS}/{folder.name}/SKILL.md: needs a one-line `description` "
                         f"(1-{MAX_DESCRIPTION} characters) so it loads when relevant")
        if not description.startswith(('"', "'")) and (": " in description or " #" in description):
            found.append(f"{SKILLS}/{folder.name}/SKILL.md: an unquoted `description` with "
                         "': ' or ' #' is not valid YAML; reword or quote it")
        if folder.name in BUILT_IN:
            found.append(f"{SKILLS}/{folder.name}: this name is a built-in Claude Code command; "
                         "a project skill would take its place")
        if f"`{folder.name}`" not in index:
            found.append(f"CLAUDE.md does not list the skill `{folder.name}`")
    return found


def problems(root: Path) -> list[str]:
    return size_problems(root) + skill_problems(root)


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1]
    found = problems(root)
    for problem in found:
        print(f"::error::{problem}" if len(argv) > 1 else problem, file=sys.stderr)
    if not found:
        print(f"Instruction files: {', '.join(FILES)} within {MAX_LINES} lines; skills valid.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
