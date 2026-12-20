"""scripts/typecheck.py: mypy fails CI on new errors only, against scripts/mypy_baseline.json."""
import json
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from scripts import typecheck


def _line(file: str, line: int, code: str, message: str, severity: str = "error") -> str:
    return json.dumps({"file": file, "line": line, "column": 1, "message": message,
                       "hint": None, "code": code, "severity": severity})


OLD = "\n".join([
    _line("app\\a.py", 10, "arg-type", 'Argument 1 to "f" has incompatible type "int"'),
    _line("app\\a.py", 20, "arg-type", 'Argument 1 to "g" has incompatible type "str"'),
    _line("api/b.py", 5, "assignment", 'Incompatible types in assignment'),
    _line("api/b.py", 6, "misc", "a note", severity="note"),        # notes do not count
    "Found 3 errors in 2 files",
])
ARG = ("app/a.py", "arg-type", 'Argument 1 to "_" has incompatible type "_"')


@pytest.fixture
def baseline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "baseline.json"
    typecheck.dump(typecheck.parse(OLD), path)
    monkeypatch.setattr(typecheck, "BASELINE", path)
    return path


def test_errors_are_counted_per_file_code_and_message_shape() -> None:
    assert typecheck.parse(OLD) == Counter({
        ARG: 2, ("api/b.py", "assignment", "Incompatible types in assignment"): 1})


def test_a_moved_renamed_or_reworded_old_error_is_not_new() -> None:
    changed = OLD.replace('"line": 10', '"line": 99').replace('\\"int\\"', '\\"A | B | C\\"').replace(
        'to \\"f\\"', 'to \\"renamed\\"')
    assert '\\"A | B | C\\"' in changed and 'to \\"renamed\\"' in changed
    assert typecheck.compare(typecheck.parse(OLD), typecheck.parse(changed)) == ([], [])


def test_one_more_of_a_known_error_or_a_new_error_is_new() -> None:
    more = OLD + "\n" + _line("app/a.py", 30, "arg-type", 'Argument 1 to "h" has incompatible '
                              'type "bytes"') + "\n" + _line("app/c.py", 1, "return-value", "x")
    new, fixed = typecheck.compare(typecheck.parse(OLD), typecheck.parse(more))
    assert new == [ARG, ("app/c.py", "return-value", "x")] and fixed == []


def test_the_check_fails_on_a_new_error_and_shows_mypys_line(
        baseline: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(typecheck, "run_mypy",
                        lambda: OLD + "\n" + _line("app/c.py", 7, "return-value", 'Bad "x"'))
    assert typecheck.main([]) == 1
    assert 'app/c.py:7: [return-value] Bad "x"' in capsys.readouterr().out


def test_a_fixed_error_passes_and_is_reported(
        baseline: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(typecheck, "run_mypy", lambda: "\n".join(OLD.splitlines()[1:]))
    assert typecheck.main([]) == 0
    assert "1 kind(s) of baseline error fixed" in capsys.readouterr().out


def test_update_shrinks_the_baseline_but_refuses_to_grow_it(
        baseline: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grown = OLD + "\n" + _line("app/c.py", 1, "return-value", "x")
    monkeypatch.setattr(typecheck, "run_mypy", lambda: grown)
    assert typecheck.main(["--update"]) == 1
    assert typecheck.load(baseline) == typecheck.parse(OLD)            # untouched
    swapped = "\n".join(OLD.splitlines()[1:]) + "\n" + _line("app/c.py", 1, "return-value", "y")
    monkeypatch.setattr(typecheck, "run_mypy", lambda: swapped)       # same total, a new key
    assert typecheck.main(["--update"]) == 1
    monkeypatch.setattr(typecheck, "run_mypy", lambda: grown)
    assert typecheck.main(["--update", "--allow-growth"]) == 0
    assert typecheck.load(baseline) == typecheck.parse(grown)
    monkeypatch.setattr(typecheck, "run_mypy", lambda: OLD)
    assert typecheck.main(["--update"]) == 0                           # shrinking is fine
    assert typecheck.load(baseline) == typecheck.parse(OLD)


@pytest.mark.parametrize(("code", "stdout"), [(2, ""), (1, ""), (1, "Found 1 error")])
def test_a_mypy_that_did_not_run_fails_loudly(monkeypatch: pytest.MonkeyPatch, code: int,
                                              stdout: str) -> None:
    done = subprocess.CompletedProcess([], code, stdout=stdout, stderr="No module named mypy")
    monkeypatch.setattr(typecheck.subprocess, "run", lambda *a, **k: done)
    with pytest.raises(SystemExit, match="mypy did not run"):
        typecheck.run_mypy()


@pytest.mark.parametrize("argv", [["--updte"], ["--allow-growth"]])
def test_unknown_or_incomplete_arguments_are_refused(argv: list[str]) -> None:
    assert typecheck.main(argv) == 2


def test_a_missing_baseline_is_a_clear_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                               capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(typecheck, "BASELINE", tmp_path / "scripts" / "none.json")
    monkeypatch.setattr(typecheck, "ROOT", tmp_path)
    monkeypatch.setattr(typecheck, "run_mypy", lambda: OLD)
    assert typecheck.main([]) == 2 and "is missing" in capsys.readouterr().out


def test_the_committed_baseline_covers_app_and_api_only() -> None:
    files = {f for f, _, _ in typecheck.load(typecheck.BASELINE)}
    assert files and all(f.startswith(("app/", "api/")) for f in files), files
