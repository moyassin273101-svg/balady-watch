"""scripts/hooks/file_size.py: the file size rule checked at commit time."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "file_size", Path(__file__).resolve().parents[1] / "scripts" / "hooks" / "file_size.py")
file_size = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(file_size)


@pytest.mark.parametrize(("path", "limit"), [
    ("app/services/robots.py", 300), ("web/src/components/case-detail.tsx", 300),
    ("web/src/lib/kpi.ts", 300), (r"scripts\review_gate.py", 300),
    ("tests/test_robots.py", 500), ("tests/conftest.py", 500),
    ("web/src/lib/kpi.test.ts", 500), ("web/src/__tests__/page.tsx", 500),
    ("openapi.json", None), ("web/src/types/api.d.ts", None),
    ("alembic/versions/0009_agent_steps_case_events.py", None),
    ("docs/DESIGN.md", None), ("web/package.json", None),
    # generated Zod schemas: only <name>.gen.ts directly in web/src/schemas/generated/
    ("web/src/schemas/generated/zod.gen.ts", None),
    (r"web\src\schemas\generated\zod.gen.ts", None),
    ("web/src/schemas/generated/index.ts", 300),            # hand-written in that folder
    ("web/src/schemas/generated/helpers.gen.tsx", 300),
    ("web/src/schemas/generated/zod.gen.test.ts", 500),
    ("web/src/schemas/generated/zod.test.gen.ts", 500),
    ("web/src/schemas/generated/sub/zod.gen.ts", 300),      # no sub-folders
    ("web/src/schemas/zod.gen.ts", 300), ("web/src/schemas/generated/.gen.ts", 300),
    ("other/web/src/schemas/generated/zod.gen.ts", 300),
    ("web/src/schemas/generated/zod.gen.ts.ts", 300),
])
def test_limits(path: str, limit: int | None) -> None:
    assert file_size.limit_for(path) == limit


def test_new_files_must_fit_and_long_files_may_only_shrink() -> None:
    problem = file_size.problem
    assert problem("app/x.py", 300, None) is None
    assert "new file with 301 lines (limit 300)" in problem("app/x.py", 301, None)
    assert problem("tests/test_x.py", 500, None) is None
    assert problem("tests/test_x.py", 501, None) is not None
    assert "801 -> 802" in problem("app/services/robots.py", 802, 801)   # grew
    assert problem("app/services/robots.py", 801, 801) is None           # edited, same size
    assert problem("app/services/robots.py", 659, 801) is None           # shrank
    assert problem("app/x.py", 301, 299) is not None                     # crossed the limit
    assert problem("alembic/versions/0001_baseline.py", 900, None) is None


def test_generated_schemas_are_exempt_but_hand_written_files_beside_them_are_not() -> None:
    problem = file_size.problem
    assert problem("web/src/schemas/generated/zod.gen.ts", 4000, None) is None
    assert problem("web/src/schemas/generated/zod.gen.ts", 4500, 4000) is None
    assert "limit 300" in problem("web/src/schemas/generated/extra.ts", 301, None)
    assert "limit 300" in problem("web/src/schemas/generated/sub/zod.gen.ts", 301, None)
    assert "limit 500" in problem("web/src/schemas/generated/zod.gen.test.ts", 501, None)
