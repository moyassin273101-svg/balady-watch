"""Which heavy CI jobs a pull request needs (ci.yml, job "Changed paths").

    ci_paths.py <file with one changed path per line>     prints backend=true|false and
                                                          infra=true|false ($GITHUB_OUTPUT)

backend: the integration job (Postgres + Temporal). infra: docker compose up + smoke checks.
A path this file does not know runs both (the safe side); only changes known to touch neither
skip a job. The jobs the main ruleset requires are never filtered: they run on every PR.
"""

from __future__ import annotations

import sys
from pathlib import Path

CI = ".github/workflows/ci.yml"
# Nothing here is read by the integration tests or by the local stack.
NEITHER = ("web/", "docs/", "reviews/", ".github/")
# Backend code and its tests: the stack (infra/, scripts/infra.ps1) does not read them.
BACKEND_ONLY = ("app/", "api/", "agents/", "workflows/", "orchestrator/", "alembic/", "tests/",
                "dashboard/", "samples/")
BACKEND_FILES = ("cli.py", "cli_demo.py", "openapi.json", "alembic.ini")


def needs(paths: list[str]) -> tuple[bool, bool]:
    """(backend, infra) for the changed paths. No path at all: both (nothing to go by)."""
    backend = infra = not paths
    for path in paths:
        if path != CI and (path.startswith(NEITHER) or path.endswith(".md")):
            continue
        backend = True
        if not (path.startswith(BACKEND_ONLY) or path in BACKEND_FILES):
            infra = True                    # infra/, scripts/, pyproject.toml, ci.yml, unknown
    return backend, infra


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    lines = Path(argv[1]).read_text(encoding="utf-8").splitlines()
    backend, infra = needs([line.strip() for line in lines if line.strip()])
    print(f"backend={str(backend).lower()}\ninfra={str(infra).lower()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
