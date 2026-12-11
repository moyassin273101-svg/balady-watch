"""Rule 6 (AGENTS.md "Security non-negotiables"): no secrets in git. gitleaks scans staged
changes (pre-commit) and the full history (CI job "Secrets scan"); this test keeps the files
that hold secrets out of git in the first place."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRET_FILES = [".env", ".env.local", ".env.production", "infra/.env", "certs/server.pem",
                "tls.key", "keycloak/realm.p12", "client.pfx", "id_rsa", "id_rsa.pub",
                "deploy/id_ed25519", ".playwright-mcp/secrets.env"]
KEPT = [".env.example", "app/services/id_codec.py", "docs/keys.md"]


def _ignored(path: str) -> bool:
    git = shutil.which("git")
    assert git, "git is needed for this test"
    result = subprocess.run([git, "check-ignore", "-q", "--no-index", path], cwd=ROOT,  # noqa: S603
                            capture_output=True, check=False)
    assert result.returncode in (0, 1), result.stderr
    return result.returncode == 0


@pytest.mark.parametrize("path", SECRET_FILES)
def test_secret_files_are_git_ignored(path: str) -> None:
    assert _ignored(path), f"{path} would be committed: add it to .gitignore"


@pytest.mark.parametrize("path", KEPT)
def test_ordinary_files_are_not_ignored(path: str) -> None:
    assert not _ignored(path)


def test_no_secret_file_is_tracked() -> None:
    git = shutil.which("git")
    assert git
    bad = subprocess.run([git, "ls-files", "-ci", "--exclude-standard"], cwd=ROOT,  # noqa: S603
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert bad == [], f"tracked although ignored (remove from git and rotate): {bad}"


def test_gitleaks_runs_in_pre_commit_and_on_the_full_history_in_ci() -> None:
    hooks = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "id: gitleaks" in hooks
    assert "gitleaks" in ci and "fetch-depth: 0" in ci and "--log-opts" not in ci
