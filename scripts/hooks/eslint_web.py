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
        install = "pnpm install --frozen-lockfile" if (WEB / "pnpm-lock.yaml").exists() else "npm ci"
        print(f"eslint-web: web/node_modules is missing. Run `{install}` in web/ and commit again.",
              file=sys.stderr)
        return 1
    npx = shutil.which("npx")
    if npx is None:
        print("eslint-web: npx not found (install Node.js).", file=sys.stderr)
        return 1
    return subprocess.run([npx, "--no-install", "eslint", *files], cwd=WEB, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
