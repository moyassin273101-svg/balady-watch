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


SHELL = shutil.which("pwsh") or shutil.which("powershell")
HELPER = ROOT / "scripts" / "playwright_secrets.ps1"


def make_secrets(root: Path, dotenv: str | None) -> tuple[subprocess.CompletedProcess[str], bytes]:
    if dotenv is not None:
        (root / ".env").write_text(dotenv, encoding="utf-8")
    result = subprocess.run([SHELL, "-NoProfile", "-NonInteractive", "-File", str(HELPER),
                             "-Root", str(root)], capture_output=True, text=True, check=False)
    secrets = root / ".playwright-mcp" / "secrets.env"
    assert result.returncode == 0, result.stderr
    assert secrets.is_file(), "the helper wrote no secrets file"
    return result, secrets.read_bytes()


@pytest.mark.skipif(SHELL is None, reason="PowerShell not installed")
@pytest.mark.parametrize(("dotenv", "expected"), [
    ("A=1\nKC_DEMO_PASSWORD=dummy-Value_1\nB=2\n", b"KC_DEMO_PASSWORD='dummy-Value_1'\n"),
    ('KC_DEMO_PASSWORD="quoted pass"\n', b"KC_DEMO_PASSWORD='quoted pass'\n"),
    ("KC_DEMO_PASSWORD='single'\n", b"KC_DEMO_PASSWORD='single'\n"),
    ("KC_DEMO_PASSWORD=plain # a comment\n", b"KC_DEMO_PASSWORD='plain'\n"),
    ("KC_DEMO_PASSWORD=ab#cd\n", b"KC_DEMO_PASSWORD='ab#cd'\n"),
    ('KC_DEMO_PASSWORD="it\'s"\n', b'KC_DEMO_PASSWORD="it\'s"\n'),
])
def test_helper_copies_only_the_demo_password(tmp_path: Path, dotenv: str,
                                              expected: bytes) -> None:
    """Written quoted, so Playwright's dotenv parser reads back the same characters."""
    result, content = make_secrets(tmp_path, dotenv)
    assert content == expected                      # nothing else from .env, no BOM
    value = expected.split(b"=", 1)[1].strip()[1:-1].decode()
    assert value not in result.stdout + result.stderr  # never printed


@pytest.mark.skipif(SHELL is None, reason="PowerShell not installed")
@pytest.mark.parametrize("dotenv", [None, "A=1\n", "KC_DEMO_PASSWORD=\n"])
def test_helper_writes_an_empty_file_and_warns_without_a_password(tmp_path: Path,
                                                                  dotenv: str | None) -> None:
    result, content = make_secrets(tmp_path, dotenv)
    assert result.returncode == 0, result.stderr
    assert content == b""
    assert "No KC_DEMO_PASSWORD" in result.stdout + result.stderr


@pytest.mark.skipif(SHELL is None, reason="PowerShell not installed")
def test_helper_leaves_an_existing_file_alone(tmp_path: Path) -> None:
    (tmp_path / ".playwright-mcp").mkdir()
    (tmp_path / ".playwright-mcp" / "secrets.env").write_bytes(b"KC_DEMO_PASSWORD=old\n")
    result, content = make_secrets(tmp_path, "KC_DEMO_PASSWORD=new\n")
    assert result.returncode == 0, result.stderr
    assert content == b"KC_DEMO_PASSWORD=old\n"
