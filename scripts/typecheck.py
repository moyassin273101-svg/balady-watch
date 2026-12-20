"""mypy on app/ and api/ (settings: pyproject.toml [tool.mypy]); fails on new errors only.

The errors that existed when the check was added are in scripts/mypy_baseline.json, counted
per (file, error code, message shape). The shape is the message without its line number and
with every quoted part replaced by "_", so an edit above an old error, a renamed variable or a
library whose stubs name a quoted type differently does not make it "new". Unquoted text is
kept as it is (a few messages name types without quotes). A key whose count grows, or a new key, fails the check; the failure prints mypy's own
lines for it.

Fixing an old error is welcome: the script says so, and `--update` rewrites the baseline. It
refuses a baseline with any new key or higher count unless `--allow-growth` is given (a library bump that changes
how many errors mypy reports, never new code to get past the check; say why in the PR).

    python scripts/typecheck.py                  # check (CI)
    python scripts/typecheck.py --update         # shrink the baseline after fixing old errors
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "scripts" / "mypy_baseline.json"
QUOTED = re.compile(r'"[^"]*"')
Key = tuple[str, str, str]


def _errors(output: str) -> list[dict]:
    """mypy's JSON lines (`--output json`), errors only (notes left out)."""
    items = (json.loads(line) for line in output.splitlines() if line.startswith("{"))
    return [i for i in items if i.get("severity") == "error"]


def key(item: dict) -> Key:
    return (item["file"].replace("\\", "/"), item.get("code") or "",
            QUOTED.sub('"_"', item["message"]))


def parse(output: str) -> Counter[Key]:
    """Count the errors per (file, code, message shape)."""
    return Counter(key(i) for i in _errors(output))


def compare(baseline: Counter[Key], found: Counter[Key]) -> tuple[list[Key], list[Key]]:
    """(new keys, fixed keys): a key above its baseline count is new, below it is fixed."""
    new = sorted(k for k, n in found.items() if n > baseline[k])
    fixed = sorted(k for k, n in baseline.items() if n > found[k])
    return new, fixed


def load(path: Path) -> Counter[Key]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return Counter({(r["file"], r["code"], r["message"]): r["count"] for r in rows})


def dump(found: Counter[Key], path: Path) -> None:
    rows = [{"file": f, "code": c, "message": m, "count": n}
            for (f, c, m), n in sorted(found.items())]
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                    newline="\n")


def run_mypy() -> str:
    done = subprocess.run([sys.executable, "-m", "mypy", "--output", "json"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode not in (0, 1) or (done.returncode == 1 and not _errors(done.stdout)):
        sys.exit(f"mypy did not run (exit {done.returncode}):\n{done.stderr or done.stdout}")
    return done.stdout


def _show(keys: list[Key], output: str) -> list[str]:
    wanted = set(keys)
    return [f"  {i['file']}:{i['line']}: [{i.get('code')}] {i['message']}"
            for i in _errors(output) if key(i) in wanted]


def update(found: Counter[Key], output: str, allow_growth: bool) -> int:
    old = load(BASELINE) if BASELINE.exists() else Counter()
    new, _ = compare(old, found)
    if old and new and not allow_growth:
        print("refused: these errors are not in the baseline (fix them, or --allow-growth "
              "with a reason in the PR):")
        print("\n".join(_show(new, output)))
        return 1
    dump(found, BASELINE)
    print(f"baseline written: {sum(found.values())} errors")
    return 0


def main(argv: list[str]) -> int:
    unknown = set(argv) - {"--update", "--allow-growth"}
    if unknown or ("--allow-growth" in argv and "--update" not in argv):
        print(f"usage: python scripts/typecheck.py [--update [--allow-growth]] (got {argv})")
        return 2
    output = run_mypy()
    found = parse(output)
    if "--update" in argv:
        return update(found, output, "--allow-growth" in argv)
    if not BASELINE.exists():
        print(f"{BASELINE.relative_to(ROOT)} is missing: create it with --update")
        return 2
    baseline = load(BASELINE)
    new, fixed = compare(baseline, found)
    if fixed:
        print(f"{len(fixed)} kind(s) of baseline error fixed; shrink the baseline with --update:")
        print("\n".join(f"  {f}: [{c}] {m}" for f, c, m in fixed))
    if new:
        print(f"new type errors (not in scripts/mypy_baseline.json), {len(new)} kind(s):")
        print("\n".join(_show(new, output)))
        return 1
    print(f"no new type errors ({sum(found.values())} known, in the baseline)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
