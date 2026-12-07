"""The .githooks/pre-commit wrapper, run by real git in a repo with a linked worktree.

The real pre-commit tool is replaced by a stub (found through the wrapper's .venv lookup)
that records each call, so the tests need no network and no hook environments.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-commit"
STUB = '#!/bin/sh\necho "stub pre-commit $*" >> "$(git rev-parse --git-common-dir)/stub.log"\n'


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True,
                          text=True, encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


@pytest.fixture
def worktree(tmp_path: Path) -> tuple[Path, Path]:
    """A main clone with the hook installed, and a linked worktree on a diverged branch."""
    main, wt = tmp_path / "main", tmp_path / "wt"
    git(tmp_path, "init", "-q", "-b", "main", str(main))
    for key, value in (("user.name", "T"), ("user.email", "t@example.test"),
                       ("core.autocrlf", "false")):
        git(main, "config", key, value)
    (main / ".githooks").mkdir()
    shutil.copyfile(HOOK, main / ".githooks" / "pre-commit")
    # copyfile drops the mode bits; on Linux/macOS git ignores a hook that is not executable.
    (main / ".githooks" / "pre-commit").chmod(0o755)
    write(main / ".gitignore", ".venv/\n")
    write(main / "a.txt", "a\n")
    git(main, "add", ".")
    git(main, "commit", "-q", "-m", "init")
    git(main, "config", "core.hooksPath", ".githooks")
    # The stub is in the main clone's .venv only: the wrapper must find it from the worktree.
    for name in (".venv/Scripts/pre-commit.exe", ".venv/bin/pre-commit"):
        write(main / name, STUB)
        (main / name).chmod(0o755)
    git(main, "worktree", "add", "-q", "-b", "side", str(wt))
    write(wt / "side.txt", "side\n")
    git(wt, "add", "side.txt")
    git(wt, "commit", "-q", "-m", "side")
    write(main / "main.txt", "main\n")
    git(main, "add", "main.txt")
    git(main, "commit", "-q", "-m", "main change")
    return main, wt


def stub_calls(main: Path) -> int:
    log = main / ".git" / "stub.log"
    return len(log.read_text().splitlines()) if log.exists() else 0


def test_merge_commit_in_a_worktree_runs_pre_commit(worktree: tuple[Path, Path]) -> None:
    main, wt = worktree
    git(wt, "merge", "--no-commit", "--no-ff", "main")
    before = stub_calls(main)
    git(wt, "commit", "--no-edit")
    assert stub_calls(main) == before + 1
    assert len(git(wt, "log", "-1", "--format=%P").stdout.split()) == 2   # a real merge


def test_broken_merge_head_in_a_worktree_stops_with_the_way_out(
        worktree: tuple[Path, Path]) -> None:
    main, wt = worktree
    git(wt, "merge", "--no-commit", "--no-ff", "main")
    merge_head = Path(git(wt, "rev-parse", "--git-path", "MERGE_HEAD").stdout.strip())
    if not merge_head.is_absolute():
        merge_head = wt / merge_head
    assert "worktrees" in merge_head.as_posix()          # per-worktree git dir, not main's
    merge_head.write_text("1" * 40 + "\n")              # names no commit
    before = stub_calls(main)
    done = git(wt, "commit", "--no-edit", check=False)
    assert done.returncode != 0
    assert "MERGE_HEAD" in done.stderr and "git merge --abort" in done.stderr
    assert "bad revision" not in done.stderr
    assert stub_calls(main) == before                  # pre-commit never ran
    # The way out works: abort, merge again, commit.
    git(wt, "merge", "--abort")
    git(wt, "merge", "--no-commit", "--no-ff", "main")
    git(wt, "commit", "--no-edit")
    assert stub_calls(main) == before + 1


def test_ordinary_commit_is_unaffected(worktree: tuple[Path, Path]) -> None:
    main, wt = worktree
    write(wt / "b.txt", "b\n")
    git(wt, "add", "b.txt")
    before = stub_calls(main)
    git(wt, "commit", "-q", "-m", "plain")
    assert stub_calls(main) == before + 1
