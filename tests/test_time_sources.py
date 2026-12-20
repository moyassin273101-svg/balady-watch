"""One source of time (docs/CODE_RULES.md): "today" is riyadh_today(), now is utc_now().

ruff's DTZ003/DTZ005/DTZ011 refuse the calls; this test also catches a bare reference such
as a column's `default=datetime.utcnow`, which ruff does not see.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("app", "api", "agents", "workflows", "tests")
FORBIDDEN = re.compile(r"\butc" + r"now\b|\bdate\.to" + r"day\b|\bdatetime\.now\(\s*\)")


def _sources() -> list[Path]:
    files = [p for folder in FOLDERS for p in (ROOT / folder).rglob("*.py")
             if p.resolve() != Path(__file__).resolve()]          # its own examples
    return [*files, ROOT / "cli.py"]


def test_no_machine_clock_in_code_or_tests() -> None:
    hits = [f"{path.relative_to(ROOT)}:{n}: {line.strip()}"
            for path in _sources()
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if FORBIDDEN.search(line)]
    assert hits == [], "use app.timeutil.riyadh_today() / utc_now():\n" + "\n".join(hits)


def test_the_check_finds_a_bare_reference() -> None:
    assert FORBIDDEN.search("created_at = Column(DateTime, default=datetime.utc" + "now)")
    assert FORBIDDEN.search("day = date.to" + "day()")
    assert FORBIDDEN.search("at = datetime.now()")
    assert not FORBIDDEN.search("at = datetime.now(UTC)")
