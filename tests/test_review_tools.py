"""Review tooling helpers: the Gemini reviewer and the web/ eslint hook (no network)."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "hooks"))
import eslint_web  # noqa: E402
import review_gemini  # noqa: E402


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    prompt = tmp_path / "p.md"
    prompt.write_text("Review it.", encoding="utf-8")
    diff = tmp_path / "d.diff"
    diff.write_text("+x = 1\n", encoding="utf-8")
    return {"prompt": prompt, "diff": diff, "out": tmp_path / "out.md", "root": tmp_path}


def fake_genai(monkeypatch: pytest.MonkeyPatch, answer: str | None = None,
               error: Exception | None = None) -> list[str]:
    """Install a fake google.genai module; returns the prompts it received."""
    seen: list[str] = []

    class Models:
        def generate_content(self, model: str, contents: str) -> object:
            seen.append(contents)
            if error is not None:
                raise error
            return types.SimpleNamespace(text=answer)

    class Client:
        def __init__(self, api_key: str) -> None:
            self.models = Models()

    google = types.ModuleType("google")
    google.genai = types.SimpleNamespace(Client=Client)
    monkeypatch.setitem(sys.modules, "google", google)
    return seen


def run_main(monkeypatch: pytest.MonkeyPatch, f: dict[str, Path]) -> int:
    monkeypatch.setattr(sys, "argv", ["review_gemini.py", "--prompt", str(f["prompt"]),
                                      "--diff", str(f["diff"]), "--model", "m",
                                      "--out", str(f["out"])])
    return review_gemini.main()


def test_api_key_comes_from_env_then_dotenv(monkeypatch: pytest.MonkeyPatch,
                                            tmp_path: Path) -> None:
    monkeypatch.setattr(review_gemini, "ROOT", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(review_gemini, "user_env", lambda name: None)
    assert review_gemini.api_key() is None
    (tmp_path / ".env").write_text('OTHER=1\nGEMINI_API_KEY="from-dotenv"\n', encoding="utf-8")
    assert review_gemini.api_key() == "from-dotenv"
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert review_gemini.api_key() == "from-env"


def test_no_key_exits_4(monkeypatch: pytest.MonkeyPatch, files: dict[str, Path]) -> None:
    monkeypatch.setattr(review_gemini, "api_key", lambda: None)
    assert run_main(monkeypatch, files) == 4


def test_answer_is_written_with_lf_and_context_is_sent(
        monkeypatch: pytest.MonkeyPatch, files: dict[str, Path]) -> None:
    monkeypatch.setattr(review_gemini, "api_key", lambda: "k")
    seen = fake_genai(monkeypatch, answer="### Verdict\n`approve`\n\n### Findings\nNone.")
    assert run_main(monkeypatch, files) == 0
    assert b"\r\n" not in files["out"].read_bytes()
    assert "docs/REVIEW_CHECKLIST.md" in seen[0] and "+x = 1" in seen[0]
    assert "===== .env" not in seen[0]


@pytest.mark.parametrize("message, code", [("429 RESOURCE_EXHAUSTED", 3),
                                           ("You exceeded your current quota", 3),
                                           ("404 NOT_FOUND model", 1)])
def test_errors_map_to_limit_or_failure_and_hide_the_key(
        monkeypatch: pytest.MonkeyPatch, files: dict[str, Path],
        capsys: pytest.CaptureFixture[str], message: str, code: int) -> None:
    monkeypatch.setattr(review_gemini, "api_key", lambda: "SECRETKEY")
    fake_genai(monkeypatch, error=RuntimeError(f"{message} for key SECRETKEY"))
    assert run_main(monkeypatch, files) == code
    assert "SECRETKEY" not in capsys.readouterr().err


def test_eslint_hook_ignores_non_web_files() -> None:
    assert eslint_web.main(["app/x.py", "webby/y.ts"]) == 0


def test_eslint_hook_fails_clearly_without_node_modules(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(eslint_web, "WEB", tmp_path / "web")
    assert eslint_web.main(["web/src/a.tsx"]) == 1
    assert "npm ci" in capsys.readouterr().err


def test_eslint_hook_runs_web_eslint_on_web_relative_paths(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "node_modules" / ".bin").mkdir(parents=True)
    monkeypatch.setattr(eslint_web, "WEB", web)
    monkeypatch.setattr(eslint_web.shutil, "which", lambda name: "npx")
    calls: list[tuple[list[str], Path]] = []

    def fake_run(cmd: list[str], cwd: Path, check: bool) -> object:
        calls.append((cmd, cwd))
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(eslint_web.subprocess, "run", fake_run)
    assert eslint_web.main(["web/src/a.tsx", "app/b.py"]) == 0
    assert calls == [(["npx", "--no-install", "eslint", str(Path("src/a.tsx"))], web)]


def test_powershell_scripts_are_ascii_only() -> None:
    """Windows PowerShell 5.1 reads a BOM-less script as ANSI: a UTF-8 em dash turns into a
    curly quote and breaks parsing of the whole file."""
    for script in (Path(__file__).resolve().parents[1] / "scripts").glob("*.ps1"):
        text = script.read_bytes()
        assert text.isascii(), f"{script.name} has non-ASCII bytes"


def test_owner_round_format_matches_the_gate_tests() -> None:
    """review.ps1 -OwnerApprove writes what tests/test_review_gate.py:owner_text() parses."""
    ps1 = (Path(__file__).resolve().parents[1] / "scripts" / "review.ps1").read_text("ascii")
    for piece in ("_Reviewer: owner ($signer; owner approval, not an AI review) - $Base...$head on",
                  "### Verdict`nowner approval", "### Reason`n$why",
                  "### Approved commits`n$list", "### Findings`nNone."):
        assert piece in ps1, piece


def test_the_opencode_reviewer_is_called_the_way_opencode_2_accepts() -> None:
    """opencode 2.x refuses `run --dir` and an uppercase --log-level: either one made the
    first two backend reviewers fail before they started. The reviewers start in the repo
    root through the process's working directory instead."""
    ps1 = (Path(__file__).resolve().parents[1] / "scripts" / "review.ps1").read_text("ascii")
    [call] = [line for line in ps1.splitlines() if 'Run-Watched "opencode run' in line]
    assert "--dir" not in call and "--agent reviewer" in call
    assert "--log-level warn " in call
    assert "$psi.WorkingDirectory = $root" in ps1


def test_api_key_falls_back_to_the_windows_user_environment(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A User variable set after the shell started: neither process env nor .env has it."""
    monkeypatch.setattr(review_gemini, "ROOT", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(review_gemini, "user_env",
                        lambda name: "from-user-env" if name == "GEMINI_API_KEY" else None)
    assert review_gemini.api_key() == "from-user-env"
    (tmp_path / ".env").write_text("GEMINI_API_KEY=from-dotenv\n", encoding="utf-8")
    assert review_gemini.api_key() == "from-dotenv"           # the worktree .env still wins


def test_user_env_reads_nothing_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(review_gemini.sys, "platform", "linux")
    assert review_gemini.user_env("GEMINI_API_KEY") is None


def test_the_opencode_reviewer_agent_denies_everything_but_reading() -> None:
    """opencode 2.x: the last matching rule wins and an unmatched action is "ask", which a
    non-interactive run cancels. The first rule denies everything; only read, glob and grep
    are allowed after it, and the .env denials come after the read allow."""
    import re
    text = (Path(__file__).resolve().parents[1] / ".opencode/agents/reviewer.md").read_text("utf-8")
    found = re.findall(r'- action: "?([^"\n]+)"?\n\s+resource: "([^"]+)"\n\s+effect: (\w+)',
                       text.split("---")[1])
    rules = [{"action": a, "resource": r, "effect": e} for a, r, e in found]
    assert len(rules) == text.split("---")[1].count("effect:")
    assert rules[0] == {"action": "*", "resource": "*", "effect": "deny"}
    assert {r["action"] for r in rules if r["effect"] == "allow"} == {"read", "glob", "grep"}
    order = [(r["action"], r["resource"], r["effect"]) for r in rules]
    assert order.index(("read", "*.env", "deny")) > order.index(("read", "*", "allow"))
    assert order.index(("read", "*.env.*", "deny")) > order.index(("read", "*", "allow"))
