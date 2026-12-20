"""scripts/typecheck.py: mypy fails CI on new errors only, against scripts/mypy_baseline.json."""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import typecheck  # noqa: E402


def _line(file: str, line: int, code: str, message: str, severity: str = "error") -> str:
    return json.dumps({"file": file, "line": line, "column": 1, "message": message,
                       "hint": None, "code": code, "severity": severity})


OLD = "\n".join([
    _line("app\\a.py", 10, "arg-type", "bad arg"),
    _line("app\\a.py", 20, "arg-type", "bad arg"),
    _line("api/b.py", 5, "assignment", "bad assign"),
    _line("api/b.py", 6, "misc", "a note", severity="note"),        # notes do not count
    "Found 3 errors in 2 files",
])


def test_errors_are_counted_per_file_code_and_message_without_lines() -> None:
    assert typecheck.parse(OLD) == Counter({("app/a.py", "arg-type", "bad arg"): 2,
                                           ("api/b.py", "assignment", "bad assign"): 1})


def test_a_moved_old_error_is_not_new() -> None:
    moved = OLD.replace('"line": 10', '"line": 99')
    assert typecheck.compare(typecheck.parse(OLD), typecheck.parse(moved)) == ([], [])


def test_one_more_of_a_known_error_or_a_new_error_is_new() -> None:
    more = OLD + "\n" + _line("app/a.py", 30, "arg-type", "bad arg") + "\n" + _line(
        "app/c.py", 1, "return-value", "bad return")
    new, fixed = typecheck.compare(typecheck.parse(OLD), typecheck.parse(more))
    assert new == ["app/a.py: [arg-type] bad arg (x1)", "app/c.py: [return-value] bad return (x1)"]
    assert fixed == []


def test_a_fixed_error_is_reported_and_does_not_fail() -> None:
    fewer = "\n".join(OLD.splitlines()[1:])
    new, fixed = typecheck.compare(typecheck.parse(OLD), typecheck.parse(fewer))
    assert new == [] and fixed == ["app/a.py: [arg-type] bad arg (x1)"]


def test_the_baseline_round_trips(tmp_path: Path) -> None:
    found = typecheck.parse(OLD)
    typecheck.dump(found, tmp_path / "b.json")
    assert typecheck.load(tmp_path / "b.json") == found


def test_the_committed_baseline_covers_app_and_api_only() -> None:
    files = {f for f, _, _ in typecheck.load(typecheck.BASELINE)}
    assert files and all(f.startswith(("app/", "api/")) for f in files), files
