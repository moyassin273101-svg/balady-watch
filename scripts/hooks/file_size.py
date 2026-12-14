"""pre-commit hook: the file size rule (AGENTS.md "File size").

A code file (.py, .ts, .tsx) holds at most 300 lines, a test file 500. Refused: a new file
over its limit, and any file over its limit that this commit makes longer (the files that
were already too long may only shrink: move the part you change to a new file).
Function length (60 lines) is checked by the reviewers, not here.
"""
import re
import subprocess
import sys
from pathlib import PurePosixPath

CODE_LIMIT = 300
TEST_LIMIT = 500
SUFFIXES = (".py", ".ts", ".tsx")
# Generated files and migrations (one migration = one file, never split).
EXEMPT_FILES = ("openapi.json", "web/src/types/api.d.ts")
EXEMPT_DIRS = ("alembic/versions/",)
# Generated Zod schemas (@hey-api/openapi-ts from openapi.json): only `<name>.gen.ts` directly
# in this folder. A hand-written file, a test file or a sub-folder there keeps its limit.
GENERATED_SCHEMA = re.compile(r"web/src/schemas/generated/[^/]+\.gen\.ts")


def is_generated_schema(posix: str) -> bool:
    name = posix.rsplit("/", 1)[-1]
    return (GENERATED_SCHEMA.fullmatch(posix) is not None
            and ".test." not in name and ".spec." not in name)


def limit_for(path: str) -> int | None:
    """The line limit for a repo-relative path, None when the rule does not apply."""
    p = PurePosixPath(path.replace("\\", "/"))
    posix = p.as_posix()
    if (not posix.endswith(SUFFIXES) or posix in EXEMPT_FILES
            or any(posix.startswith(d) for d in EXEMPT_DIRS)
            or is_generated_schema(posix)):
        return None
    stem = p.name.split(".")[0]
    is_test = ("tests" in p.parts or "__tests__" in p.parts or stem.startswith("test_")
               or p.name == "conftest.py" or ".test." in p.name or ".spec." in p.name)
    return TEST_LIMIT if is_test else CODE_LIMIT


def problem(path: str, lines: int, lines_before: int | None) -> str | None:
    """Why the file is refused, or None. lines_before=None means a new file."""
    limit = limit_for(path)
    if limit is None or lines <= limit:
        return None
    if lines_before is None:
        return f"{path}: new file with {lines} lines (limit {limit})"
    if lines > lines_before:
        return (f"{path}: {lines_before} -> {lines} lines (limit {limit}); a file over the "
                "limit may only shrink: move the part you change to a new file")
    return None


def _git(*args: str) -> str | None:
    done = subprocess.run(["git", *args], capture_output=True)
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def _count(text: str | None) -> int | None:
    return None if text is None else len(text.splitlines())


def main(paths: list[str]) -> int:
    if _git("rev-parse", "-q", "--verify", "MERGE_HEAD") is not None:
        return 0                      # a merge brings files as they are on the other branch
    problems = []
    for path in paths:
        staged = _count(_git("show", f":{path}"))
        if staged is None:            # deleted in this commit
            continue
        found = problem(path, staged, _count(_git("show", f"HEAD:{path}")))
        if found:
            problems.append(found)
    for line in problems:
        print(line, file=sys.stderr)
    if problems:
        print("File size rule: AGENTS.md \"File size\".", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
