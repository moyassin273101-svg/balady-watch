"""mypy on app/ and api/ (settings: pyproject.toml [tool.mypy]); fails on new errors only.

The errors that existed when the check was added are in scripts/mypy_baseline.json, counted
per (file, error code, message): line numbers are left out, so an edit above an old error does
not make it "new". A key whose count grows, or a new key, fails the check. Fixing an old error
is welcome: the script says so, and `--update` rewrites the baseline (never add errors to it
to make the check pass; the review checks that the baseline only shrinks).

    python scripts/typecheck.py            # check (CI)
    python scripts/typecheck.py --update   # rewrite the baseline after fixing old errors
"""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "scripts" / "mypy_baseline.json"
Key = tuple[str, str, str]


def parse(output: str) -> Counter[Key]:
    """Count mypy's JSON lines (`--output json`) per (file, code, message); errors only."""
    found: Counter[Key] = Counter()
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        if item.get("severity") == "error":
            found[(item["file"].replace("\\", "/"), item.get("code") or "", item["message"])] += 1
    return found


def compare(baseline: Counter[Key], found: Counter[Key]) -> tuple[list[str], list[str]]:
    """(new errors, fixed errors), one line each: a key above its baseline count is new."""
    new = [f"{f}: [{c}] {m} (x{n - baseline[(f, c, m)]})"
           for (f, c, m), n in sorted(found.items()) if n > baseline[(f, c, m)]]
    fixed = [f"{f}: [{c}] {m} (x{n - found[(f, c, m)]})"
             for (f, c, m), n in sorted(baseline.items()) if n > found[(f, c, m)]]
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
    if done.returncode not in (0, 1) or (done.returncode == 1 and not done.stdout.strip()):
        sys.exit(f"mypy did not run (exit {done.returncode}):\n{done.stderr}")
    return done.stdout


def main(argv: list[str]) -> int:
    found = parse(run_mypy())
    if "--update" in argv:
        dump(found, BASELINE)
        print(f"baseline written: {sum(found.values())} errors")
        return 0
    new, fixed = compare(load(BASELINE), found)
    if fixed:
        print(f"{len(fixed)} baseline error(s) fixed; shrink the baseline with --update:")
        print("\n".join(f"  {line}" for line in fixed))
    if new:
        print(f"{len(new)} new type error(s) (not in scripts/mypy_baseline.json):")
        print("\n".join(f"  {line}" for line in new))
        return 1
    print(f"no new type errors ({sum(found.values())} known, in the baseline)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
