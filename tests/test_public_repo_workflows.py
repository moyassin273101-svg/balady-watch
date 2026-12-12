"""Public repository rules for .github/workflows (docs/SECURITY.md "Public repository"):
what a fork's pull request can and cannot reach, and the CI path filter (scripts/ci_paths.py)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from scripts import ci_paths

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = {path.name: yaml.safe_load(path.read_text(encoding="utf-8"))
             for path in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
# The checks the main ruleset (protect-main) requires: renaming or filtering one blocks every PR.
REQUIRED = {"ci.yml": ["Backend (unit tests + API contract)",
                       "Review gate (independent review or owner approval covers the PR head)",
                       "Secrets scan (gitleaks, full history)", "Web (lint + build)"],
            "security.yml": ["Security - code (semgrep, bandit)",
                             "Security - infra (trivy config, checkov)"]}
SECRET = re.compile(r"\bsecrets\.(?!GITHUB_TOKEN\b)\w+")


def _triggers(workflow: dict) -> dict:
    on = workflow.get("on", workflow.get(True))        # YAML 1.1 reads the key `on` as true
    return {name: None for name in on} if isinstance(on, list) else dict(on)


def _steps(workflow: dict) -> list[dict]:
    return [step for job in workflow["jobs"].values() for step in job.get("steps", [])]


def test_no_workflow_runs_a_forks_code_with_the_repositorys_token() -> None:
    assert len(WORKFLOWS) == 6          # a new workflow: add it to the table in docs/SECURITY.md
    for name, workflow in WORKFLOWS.items():
        assert "pull_request_target" not in _triggers(workflow), name
        assert workflow["permissions"] == {"contents": "read"}, name      # the default token


def test_untrusted_text_never_reaches_a_script() -> None:
    """A PR title, body or branch name inside `run:` is shell injection: expressions go through
    `env:` (or `with:`), and the script reads "$VAR"."""
    for name, workflow in WORKFLOWS.items():
        for step in _steps(workflow):
            assert "${{" not in step.get("run", ""), (name, step.get("name"))


def test_secrets_stay_out_of_fork_runs() -> None:
    """Secrets are used by two workflows only: the weekly scan (schedule / manual: never a PR)
    and PR-Agent, whose pull_request run is limited to this repository's own branches and whose
    comment commands are limited to the owner, members and collaborators."""
    using = {name for name, path in ((p.name, p) for p in (ROOT / ".github/workflows").iterdir())
             if SECRET.search(path.read_text(encoding="utf-8"))}
    assert using == {"security-weekly.yml", "pr-agent.yml"}
    assert set(_triggers(WORKFLOWS["security-weekly.yml"])) == {"schedule", "workflow_dispatch"}
    agent = WORKFLOWS["pr-agent.yml"]
    assert set(_triggers(agent)) == {"pull_request", "issue_comment"}
    condition = " ".join(agent["jobs"]["pr_agent"]["if"].split())
    assert "github.event.pull_request.head.repo.full_name == github.repository" in condition
    assert ('contains(fromJSON(\'["OWNER", "MEMBER", "COLLABORATOR"]\'), '
            "github.event.comment.author_association)") in condition


def test_the_write_token_of_the_dependabot_gate_is_out_of_a_forks_reach() -> None:
    gate = WORKFLOWS["dependabot-gate.yml"]
    assert set(_triggers(gate)) == {"workflow_run"}
    job = gate["jobs"]["status"]
    assert job["permissions"]["statuses"] == "write"
    condition = " ".join(job["if"].split())
    assert "github.event.workflow_run.head_repository.full_name == github.repository &&" in condition
    assert all("ref" not in step.get("with", {}) for step in job["steps"])   # default branch only


def test_required_checks_report_on_every_pr() -> None:
    """Neither a job-level `if` nor a workflow path filter on a required check; one run per PR."""
    for name, required in REQUIRED.items():
        workflow = WORKFLOWS[name]
        triggers = _triggers(workflow)
        assert triggers["pull_request"] is None, name            # no paths / branches filter
        assert workflow["concurrency"]["group"].endswith("-${{ github.ref }}")
        assert workflow["concurrency"]["cancel-in-progress"] == \
            "${{ github.event_name == 'pull_request' }}"
        jobs = {job["name"]: job for job in workflow["jobs"].values()}
        for check in required:
            condition = jobs[check].get("if", "")
            assert condition in ("", "github.event_name == 'pull_request'"), check
            assert "changes" not in str(jobs[check].get("needs", "")), check
    ci = WORKFLOWS["ci.yml"]["jobs"]
    assert ci["integration"]["if"] == "needs.changes.outputs.backend != 'false'"
    assert ci["infra"]["if"] == "needs.changes.outputs.infra != 'false'"
    assert "changes" in ci["integration"]["needs"] and "changes" in ci["infra"]["needs"]


@pytest.mark.parametrize(("paths", "backend", "infra"), [
    (["docs/SECURITY.md", "reviews/x.md", "README.md", "SECURITY.md"], False, False),
    (["web/src/app/page.tsx", "web/pnpm-lock.yaml"], False, False),
    ([".github/workflows/security.yml", ".github/dependabot.yml"], False, False),
    (["app/services/cases.py"], True, False),
    (["tests/test_rules.py", "cli.py", "alembic/versions/0016_x.py", "openapi.json"], True, False),
    (["docs/x.md", "api/main.py"], True, False),
    (["infra/docker-compose.yml"], True, True),          # app/services/seed.py reads infra/
    (["scripts/infra.ps1"], True, True), (["scripts/ci_paths.py"], True, True),
    (["pyproject.toml"], True, True), ([".env.example"], True, True),
    ([".github/workflows/ci.yml"], True, True),
    (["some/new/folder/file.bin"], True, True), (['"quoted \\303\\251.py"'], True, True),
    ([], True, True),
])
def test_ci_paths(paths: list[str], backend: bool, infra: bool) -> None:
    assert ci_paths.needs(paths) == (backend, infra)


def test_ci_paths_main(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    changed = tmp_path / "changed.txt"
    changed.write_text("docs/a.md\n\napp/db.py\n", encoding="utf-8")
    assert ci_paths.main(["x", str(changed)]) == 0
    assert capsys.readouterr().out == "backend=true\ninfra=false\n"
    assert ci_paths.main(["x"]) == 2
