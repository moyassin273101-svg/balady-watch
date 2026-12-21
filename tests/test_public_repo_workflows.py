"""Public repository rules for .github/workflows (docs/SECURITY.md "Public repository"):
what a fork's pull request can and cannot reach, and the CI path filter (scripts/ci_paths.py)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scripts import ci_paths

ROOT = Path(__file__).resolve().parents[1]
# Read as text (no YAML library: PyYAML is not a declared dependency), comments removed.
WORKFLOWS = {path.name: re.sub(r"(?m)(^|\s)#.*$", "", path.read_text(encoding="utf-8"))
             for path in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
# The checks the main ruleset (protect-main) requires: renaming or filtering one blocks every PR.
REQUIRED = {"ci.yml": ["Backend (unit tests + API contract)",
                       "Review gate (independent review or owner approval covers the PR head)",
                       "Secrets scan (gitleaks, full history)", "Web (lint + build)"],
            "security.yml": ["Security - code (semgrep, bandit)",
                             "Security - infra (trivy config, checkov)",
                             "Security - dependencies (pip-audit, pnpm audit, trivy fs)"]}
SECRET = re.compile(r"\bsecrets\.(?!GITHUB_TOKEN\b)\w+")


def _section(text: str, key: str) -> str:
    """The block of a top-level key (`on`, `jobs`, ...): up to the next top-level key."""
    found = re.search(rf"(?ms)^{key}:[^\n]*\n(.*?)(?=^\S|\Z)", text)
    return found.group(1) if found else ""


def _triggers(text: str) -> set[str]:
    return set(re.findall(r"(?m)^  (\w+):", _section(text, "on")))


def _jobs(text: str) -> dict[str, str]:
    """Job name (its `name:`, the check GitHub shows) -> the job's block."""
    blocks = re.split(r"(?m)^  (?=[\w-]+:\s*$)", _section(text, "jobs"))
    jobs = {}
    for block in (b for b in blocks if b.strip()):
        name = re.search(r'(?m)^    name: "?(.*?)"?\s*$', block)
        assert name, f"a job without a name: {block[:40]!r}"
        jobs[name.group(1)] = block
    return jobs


def _condition(job: str) -> str:
    """The job-level `if:` (4 spaces), folded to one line; "" without one."""
    found = re.search(r"(?ms)^    if:(.*?)(?=^    \S)", job)
    if not found:
        return ""
    return re.sub(r"^\$\{\{ (.*) \}\}$", r"\1", " ".join(found.group(1).replace(">-", "").split()))


def _scripts(text: str) -> list[str]:
    """Every `run:` script: the one-line form and the block form (more indented lines)."""
    scripts, lines = [], text.splitlines()
    for number, line in enumerate(lines):
        found = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", line)
        if not found:
            continue
        indent, body = len(found.group(1)), [found.group(2)]
        for following in lines[number + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            body.append(following)
        scripts.append("\n".join(body))
    return scripts


def test_the_text_reader_sees_the_workflows() -> None:
    ci = WORKFLOWS["ci.yml"]
    assert _triggers(ci) == {"pull_request", "push"}
    assert set(REQUIRED["ci.yml"]) < set(_jobs(ci)) and len(_jobs(ci)) == 8    # 7 + the type check
    assert len(_scripts(ci)) >= 15 and any("git diff --name-only" in s for s in _scripts(ci))
    assert _condition(_jobs(ci)[REQUIRED["ci.yml"][1]]) == "github.event_name == 'pull_request'"
    assert "${{" in "\n".join(_scripts("    run: echo ${{ github.head_ref }}\n"))
    assert "${{" in "\n".join(_scripts("  - run: |\n      echo x\n      echo ${{ a.b }}\n  - x: y"))


def test_no_workflow_runs_a_forks_code_with_the_repositorys_token() -> None:
    assert len(WORKFLOWS) == 6          # a new workflow: add it to the table in docs/SECURITY.md
    for name, text in WORKFLOWS.items():
        assert "pull_request_target" not in text, name
        assert _section(text, "permissions").split() == ["contents:", "read"], name  # the default


def test_untrusted_text_never_reaches_a_script() -> None:
    """A PR title, body or branch name inside `run:` is shell injection: expressions go through
    `env:` (or `with:`), and the script reads "$VAR"."""
    for name, text in WORKFLOWS.items():
        assert _scripts(text), name
        for script in _scripts(text):
            assert "${{" not in script, (name, script[:80])


def test_secrets_stay_out_of_fork_runs() -> None:
    """Secrets are used by two workflows only: the weekly scan (schedule / manual: never a PR)
    and PR-Agent, whose pull_request run is limited to this repository's own branches and whose
    comment commands are limited to the owner, members and collaborators."""
    assert {name for name, text in WORKFLOWS.items() if SECRET.search(text)} == {
        "security-weekly.yml", "pr-agent.yml"}
    assert _triggers(WORKFLOWS["security-weekly.yml"]) == {"schedule", "workflow_dispatch"}
    agent = WORKFLOWS["pr-agent.yml"]
    assert _triggers(agent) == {"pull_request", "issue_comment"}
    condition = _condition(_jobs(agent)["PR-Agent (Gemini)"])
    assert "github.event.pull_request.head.repo.full_name == github.repository" in condition
    assert ('contains(fromJSON(\'["OWNER", "MEMBER", "COLLABORATOR"]\'), '
            "github.event.comment.author_association)") in condition
    assert "needs.fallback.outputs.reviewer == 'pr-agent'" in condition


def test_the_ai_review_fallback_job_is_read_only_and_advisory() -> None:
    """It waits for CodeRabbit with a read-only token and no secret; PR-Agent runs after it."""
    agent = WORKFLOWS["pr-agent.yml"]
    job = _jobs(agent)["AI review fallback"]
    assert not SECRET.search(job) and "write" not in job
    assert "scripts/ai_review_fallback.py" in job and "persist-credentials: false" in job
    assert "needs: fallback" in _jobs(agent)["PR-Agent (Gemini)"]
    assert all("AI review fallback" not in checks for checks in REQUIRED.values())


def test_the_write_token_of_the_dependabot_gate_is_out_of_a_forks_reach() -> None:
    gate = WORKFLOWS["dependabot-gate.yml"]
    assert _triggers(gate) == {"workflow_run"}
    job = _jobs(gate)["Dependabot gate (commit status)"]
    assert "statuses: write" in job
    assert ("github.event.workflow_run.head_repository.full_name == github.repository &&"
            in _condition(job))
    assert "ref:" not in gate                                   # the default branch only


def test_required_checks_report_on_every_pr() -> None:
    """Neither a job-level `if` nor a workflow path filter on a required check; one run per PR."""
    for name, required in REQUIRED.items():
        text = WORKFLOWS[name]
        assert re.search(r"(?m)^  pull_request:\s*\n  push:", text), name   # no paths filter
        assert "paths" not in _section(text, "on"), name
        assert _section(text, "concurrency").split() == [
            "group:", f"{name.split('.')[0]}-${{{{", "github.ref", "}}", "cancel-in-progress:",
            "${{", "github.event_name", "==", "'pull_request'", "}}"], name
        jobs = _jobs(text)
        for check in required:
            assert _condition(jobs[check]) in ("", "github.event_name == 'pull_request'"), check
            assert "needs:" not in jobs[check], check
    ci = _jobs(WORKFLOWS["ci.yml"])
    heavy = {"backend": "Backend - integration (Postgres + Temporal dev server)",
             "infra": "Infra (docker compose up + smoke checks)"}
    for output, name in heavy.items():
        # an explicit 'false' is the only skip: a failed or silent "Changed paths" job runs it
        assert _condition(ci[name]) == ("!cancelled() && needs.backend.result == 'success' && "
                                        f"needs.changes.outputs.{output} != 'false'")
        assert "    needs: [backend, changes]\n" in ci[name]
    changes = ci["Changed paths (integration and infra only when needed)"]
    assert 'git show "HEAD^1:scripts/ci_paths.py"' in changes        # the base's rules


def test_the_type_check_runs_on_every_pr_and_is_not_required() -> None:
    """mypy against its baseline (ci/backend-typecheck): reported on every PR, not required
    until the owner decides (after the demo)."""
    name = "Type check (mypy on app/ and api/, new errors only)"
    job = _jobs(WORKFLOWS["ci.yml"])[name]
    assert all(name not in checks for checks in REQUIRED.values())
    assert _condition(job) == "" and "needs:" not in job
    assert "run: python scripts/typecheck.py\n" in job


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
