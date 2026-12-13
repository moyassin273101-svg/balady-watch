"""Pre-commit hook: run web/'s own eslint (web/eslint.config.mjs) on staged web/ files.

Runs from web/ so eslint picks up web's config and plugins; nothing in web/ is changed.
Fails with a clear message when web/node_modules is missing instead of skipping the check.
"""
import shutil
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"


def main(paths: list[str]) -> int:
    files = [str(Path(p).relative_to("web")) for p in paths if Path(p).parts[:1] == ("web",)]
    if not files:
        return 0
    if not (WEB / "node_modules" / ".bin").is_dir():
        print("eslint-web: web/node_modules is missing. Run `pnpm install --frozen-lockfile` in "
              "web/ and commit again.", file=sys.stderr)
        return 1
    # The project's own eslint (web/node_modules/.bin), whatever package manager is on PATH.
    eslint = shutil.which("eslint", path=str(WEB / "node_modules" / ".bin"))
    if eslint is None:
        print("eslint-web: eslint is not installed in web/node_modules. Run "
              "`pnpm install --frozen-lockfile` in web/ and commit again.", file=sys.stderr)
        return 1
    # On Windows this is eslint.CMD: CreateProcess starts a batch file given by its full path,
    # no shell needed (tests/test_review_tools.py runs a real one).
    return subprocess.run([eslint, *files], cwd=WEB, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
