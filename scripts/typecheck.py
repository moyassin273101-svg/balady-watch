"""mypy on app/ and api/ (settings: pyproject.toml [tool.mypy]); fails on new errors only.

The errors that existed when the check was added are in scripts/mypy_baseline.json, counted
per (file, error code, message shape). The shape is the message with every quoted part
replaced by "_": no line numbers and no type or variable names, so an edit above an old error,
a renamed variable or a library whose stubs name their types differently does not make it
"new". A key whose count grows, or a new key, fails the check; the failure prints mypy's own
lines for it.

Fixing an old error is welcome: the script says so, and `--update` rewrites the baseline. It
refuses a baseline that grows unless `--allow-growth` is given (a library bump that changes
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


def update(found: Counter[Key], allow_growth: bool) -> int:
    old = load(BASELINE) if BASELINE.exists() else Counter()
    if sum(found.values()) > sum(old.values()) and old and not allow_growth:
        print(f"refused: the baseline would grow from {sum(old.values())} to "
              f"{sum(found.values())} errors (fix the new ones, or --allow-growth with a reason)")
        return 1
    dump(found, BASELINE)
    print(f"baseline written: {sum(found.values())} errors")
    return 0


def main(argv: list[str]) -> int:
    output = run_mypy()
    found = parse(output)
    if "--update" in argv:
        return update(found, "--allow-growth" in argv)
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
