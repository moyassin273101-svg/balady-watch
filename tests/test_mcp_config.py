"""The agents' MCP config (.mcp.json, docs/MCP.md): the Playwright secrets file stays out of git."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ".playwright-mcp/secrets.env"


def playwright_args() -> list[str]:
    config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
    return config["mcpServers"]["playwright"]["args"]


def test_playwright_reads_its_secrets_from_the_ignored_file() -> None:
    args = playwright_args()
    assert "--secrets" in args, "the playwright server lost --secrets"
    assert args[args.index("--secrets") + 1] == SECRETS


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
@pytest.mark.parametrize("path", [SECRETS, ".playwright-mcp/page.png"])
def test_playwright_mcp_dir_is_git_ignored(path: str) -> None:
    """git check-ignore answers from .gitignore alone (--no-index: tracked or not)."""
    result = subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT,
                            capture_output=True, check=False)
    assert result.returncode == 0, f"{path} is not git-ignored: keep .playwright-mcp/ in .gitignore"


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_no_playwright_mcp_file_is_tracked() -> None:
    tracked = subprocess.run(["git", "ls-files", ".playwright-mcp"], cwd=ROOT, text=True,
                             capture_output=True, check=True).stdout
    assert tracked == ""
