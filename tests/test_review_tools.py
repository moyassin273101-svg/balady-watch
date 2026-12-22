"""Review tooling helpers: the Gemini reviewer and the web/ eslint hook (no network)."""
import os
import shutil
import subprocess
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
    assert "pnpm install --frozen-lockfile" in capsys.readouterr().err


def test_eslint_hook_runs_web_eslint_on_web_relative_paths(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "node_modules" / ".bin").mkdir(parents=True)
    monkeypatch.setattr(eslint_web, "WEB", web)
    found: list[tuple[str, str]] = []

    def fake_which(name: str, path: str) -> str:
        found.append((name, path))
        return "the-eslint"

    monkeypatch.setattr(eslint_web.shutil, "which", fake_which)
    calls: list[tuple[list[str], Path]] = []

    def fake_run(cmd: list[str], cwd: Path, check: bool) -> object:
        calls.append((cmd, cwd))
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(eslint_web.subprocess, "run", fake_run)
    assert eslint_web.main(["web/src/a.tsx", "app/b.py"]) == 0
    assert found == [("eslint", str(web / "node_modules" / ".bin"))]    # web's own, not PATH's
    assert calls == [(["the-eslint", str(Path("src/a.tsx"))], web)]


@pytest.mark.skipif(sys.platform != "win32", reason="the .cmd shim exists only on Windows")
def test_eslint_hook_starts_the_cmd_shim_on_windows(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nothing mocked: node_modules/.bin/eslint.CMD is started without a shell, gets the
    web-relative paths, and its exit code is the hook's."""
    web = tmp_path / "web"
    (web / "node_modules" / ".bin").mkdir(parents=True)
    shim = web / "node_modules" / ".bin" / "eslint.CMD"
    shim.write_text("@echo off\r\necho %*> called.txt\r\nexit /b 3\r\n", encoding="ascii")
    monkeypatch.setattr(eslint_web, "WEB", web)
    assert eslint_web.main(["web/src/a.tsx", "app/b.py"]) == 3
    assert (web / "called.txt").read_text(encoding="ascii").strip() == str(Path("src/a.tsx"))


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


def _reviewer_rules() -> list[tuple[str, str, str]]:
    import re
    text = (Path(__file__).resolve().parents[1] / ".opencode/agents/reviewer.md").read_text("utf-8")
    front = text.split("---")[1]
    rules = re.findall(r'- action: "?([^"\n]+)"?\n\s+resource: "([^"]+)"\n\s+effect: (\w+)', front)
    assert len(rules) == front.count("effect:")
    return rules


def _effect(rules: list[tuple[str, str, str]], action: str, resource: str) -> str:
    """opencode 2.x Permission.evaluate: `*` is any run of characters (also `/`), `?` one
    character, backslashes are slashes, the last matching rule wins, no match is "ask"."""
    import re

    def match(value: str, pattern: str) -> bool:
        regex = re.escape(pattern.replace("\\", "/")).replace(r"\*", ".*").replace(r"\?", ".")
        return re.fullmatch(regex, value.replace("\\", "/"), re.S | re.I) is not None

    found = [e for a, r, e in rules if match(action, a) and match(resource, r)]
    return found[-1] if found else "ask"


def test_the_opencode_reviewer_agent_denies_everything_but_reading() -> None:
    """Nothing is left to "ask" (a non-interactive run cancels it): the first rule denies
    everything, then only read and glob are allowed. grep stays denied: its resource is the
    search pattern, so no rule could keep it out of .env files."""
    rules = _reviewer_rules()
    assert rules[0] == ("*", "*", "deny")
    assert {a for a, _r, e in rules if e == "allow"} == {"read", "glob"}
    for action in ("shell", "edit", "grep", "websearch", "webfetch", "subagent", "skill",
                   "context7_query-docs", "postgres_query", "anything_new"):
        assert _effect(rules, action, "*") == "deny", action
        assert _effect(rules, action, "git push origin main") == "deny", action
    assert _effect(rules, "read", "app/services/audit.py") == "allow"
    assert _effect(rules, "glob", "**/*.py") == "allow"


@pytest.mark.parametrize("path", [
    ".env", "web/.env", "C:\\Users\\pc\\Downloads\\balady-watch\\.env", ".env.local",
    "web/.env.production", "infra/keycloak/.env.backup", "zz-probe.env", "web/.ENV",
    "infra/certs/server.pem", "server.key", "infra/keycloak/realm.p12", "cert.pfx",
    "C:\\Users\\pc\\.ssh\\id_rsa", ".ssh/id_ed25519.pub",
    ".ssh/id_ecdsa", "C:\\Users\\pc\\.ssh\\id_ecdsa.pub", "backup/keys/id_dsa", "id_dsa.pub",
    "infra/old/my_id_ecdsa_sk",
    ".playwright-mcp/secrets.env", ".playwright-mcp/page-1.png", "web/.playwright-mcp/x.yml"])
def test_the_opencode_reviewer_agent_cannot_read_secret_files(path: str) -> None:
    """The .env deny rules exist, come after the read allow, and cover every depth (also
    private keys). The matcher here mirrors opencode 2.x; the real CLI was probed with decoy
    files on 2026-12-12 (reviews/fix-backend-review-opencode-v2.md) and, for id_ecdsa / id_dsa,
    on 2026-12-13 (PR of fix/backend-review-chain-web)."""
    rules = _reviewer_rules()
    assert ("read", "*.env", "deny") in rules and ("read", "*.env.*", "deny") in rules
    assert _effect(rules, "read", path) == "deny"


def test_the_opencode_reviewer_agent_may_read_the_env_example() -> None:
    rules = _reviewer_rules()
    assert _effect(rules, "read", ".env.example") == "allow"
    assert _effect(rules, "read", "web/.env.example") == "allow"


def test_an_extra_round_needs_the_owners_logged_decision() -> None:
    """review.ps1 -ExtraRound: one round past the limit, only with the owner's entry in the
    review file for this branch, this round number and this reviewer."""
    ps1 = (Path(__file__).resolve().parents[1] / "scripts" / "review.ps1").read_text("ascii")
    guard = ps1.split("} elseif ($ExtraRound) {")[1].split("} elseif ($total")[0]
    for check in ("if (-not $entry.Success) { Fail", "if ($aiRounds -ne 3) { Fail",
                  "-ne $total + 1) { Fail", "-ne $branch) { Fail",
                  "if ($Reviewer -ne $entry.Groups[4].Value) { Fail"):
        assert check in guard, check
    assert "Extra round \\(owner decision" in guard


def test_the_claude_reviewer_cannot_read_keys_and_pnpm_audit_fails_loudly() -> None:
    """The `claude -p` reviewer cannot read SSH keys (as the opencode agent), and
    security.ps1 fails loudly when pnpm audit did not run."""
    review = (Path(__file__).resolve().parents[1] / "scripts/review.ps1").read_text(encoding="ascii")
    deny = review.split('$deny = "')[1].split('"')[0].split(" ")
    for pattern in ("Read(**/*id_rsa*)", "Read(**/*id_ed25519*)", "Read(//**/*id_rsa*)",
                    "Read(//**/*id_ed25519*)", "Read(**/*id_ecdsa*)", "Read(**/*id_dsa*)",
                    "Read(//**/*id_ecdsa*)", "Read(//**/*id_dsa*)", "Read(**/*.pem)",
                    "Read(**/.env)"):
        assert pattern in deny, pattern
    security = (Path(__file__).resolve().parents[1] / "scripts/security.ps1").read_text(encoding="ascii")
    audit = security.split("corepack pnpm audit --json")[1].split("docker run")[0]
    assert 'Test-Ran "pnpm audit" 1' in audit and "2>$null" not in audit
    assert audit.index("Test-Ran") < audit.index("Invoke-Report pnpm")


REVIEW_PS1 = Path(__file__).resolve().parents[1] / "scripts" / "review.ps1"
POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")
REVIEW_VARS = ("REVIEW_MODEL_BACKEND", "REVIEW_MODEL_BACKEND_FALLBACK", "REVIEW_MODEL_WEB",
               "REVIEW_MODEL_WEB_FALLBACK", "REVIEW_MODEL_GEMINI", "REVIEW_MODEL_CLAUDE",
               "REVIEW_AUTHOR_MODEL_BACKEND", "REVIEW_AUTHOR_MODEL_WEB", "GROQ_REVIEW_MODEL")


def _chain(tmp_path: Path, branch: str, *args: str, **env: str) -> subprocess.CompletedProcess:
    """`review.ps1 -ShowChain` on `branch` of a scratch repository (no .env, no reviewer run)."""
    def git(*cmd: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *cmd],
                       cwd=tmp_path, check=True, capture_output=True)
    if not (tmp_path / ".git").exists():
        git("init", "-q", "-b", "main")
        (tmp_path / "x.txt").write_text("x\n")
        git("add", ".")
        git("commit", "-qm", "base")
    git("checkout", "-q", "-B", branch)
    clean = {k: v for k, v in os.environ.items() if k not in REVIEW_VARS}
    return subprocess.run([POWERSHELL, "-NoProfile", "-File", str(REVIEW_PS1), "-ShowChain", *args],
                          cwd=tmp_path, env={**clean, **env}, capture_output=True, text=True,
                          timeout=120, check=False)


@pytest.mark.skipif(POWERSHELL is None, reason="needs PowerShell")
@pytest.mark.parametrize("branch", ["feat/web-tasks", "fix/web-dates", "feat/backend-x",
                                    "fix/backend-y", "docs/backend-z", "chore/backend-w"])
@pytest.mark.parametrize("env", [
    {},                                                           # the defaults
    {"REVIEW_MODEL_WEB": "claude", "REVIEW_MODEL_BACKEND": "claude"},      # an old .env
    {"REVIEW_MODEL_WEB": "claude/claude-sonnet-5-5", "REVIEW_MODEL_WEB_FALLBACK": "claude",
     "REVIEW_MODEL_BACKEND_FALLBACK": "opencode/claude-haiku-5-5"},
    {"REVIEW_AUTHOR_MODEL_WEB": "claude-sonnet-5-5", "REVIEW_AUTHOR_MODEL_BACKEND": "claude"},
    # Claude under other names: Bedrock ids, a vendor prefix, a bare family name.
    {"REVIEW_MODEL_WEB": "amazon-bedrock/anthropic.claude-sonnet-5-5-v1:0",
     "REVIEW_MODEL_BACKEND": "opencode/amazon-bedrock/us.anthropic.claude-opus-5-5-v1:0",
     "REVIEW_MODEL_WEB_FALLBACK": "litellm/sonnet-5-5", "REVIEW_MODEL_BACKEND_FALLBACK": "x/Opus"},
    {"REVIEW_AUTHOR_MODEL_WEB": "opus", "REVIEW_AUTHOR_MODEL_BACKEND": "fable-5-2"},
    {"REVIEW_AUTHOR_MODEL_WEB": "us.anthropic.claude-opus-5-5-v1:0",
     "REVIEW_AUTHOR_MODEL_BACKEND": "anthropic/x", "REVIEW_MODEL_CLAUDE": "haiku"},
])
def test_a_claude_written_branch_never_gets_a_claude_reviewer(
        tmp_path: Path, branch: str, env: dict[str, str]) -> None:
    """web/ and the backend are both written by Claude Code sessions: the default chain is
    opencode free models then Gemini, and no setting of REVIEW_MODEL_* brings Claude back."""
    result = _chain(tmp_path, branch, **env)
    chain = result.stdout.split()
    assert result.returncode == 0 and chain, result.stderr
    assert not [spec for spec in chain if "claude" in spec.lower()], chain
    assert chain[-2:] == ["gemini/gemini-3.8-flash", "groq/openai/gpt-oss-120b"]
    if not env:
        assert chain == ["coderabbit-cli", "opencode/deepseek-v4.1-flash-free",
                         "opencode/mimo-v2.6-flash-free",
                         "gemini/gemini-3.8-flash", "groq/openai/gpt-oss-120b"]
    refused = _chain(tmp_path, branch, "-Reviewer", "claude", **env)
    assert refused.returncode == 1 and "its reviewer is not Claude" in refused.stderr


@pytest.mark.skipif(POWERSHELL is None, reason="needs PowerShell")
def test_claude_reviews_only_code_a_non_claude_model_wrote(tmp_path: Path) -> None:
    """claude -p stays at the end of the chain where the author is not a Claude model, and
    the author's own model is still skipped."""
    env = {"REVIEW_AUTHOR_MODEL_WEB": "opencode/deepseek-v4.1-flash-free"}
    chain = _chain(tmp_path, "feat/web-tasks", **env).stdout.split()
    assert chain == ["coderabbit-cli", "opencode/mimo-v2.6-flash-free",
                     "gemini/gemini-3.8-flash", "groq/openai/gpt-oss-120b",
                     "claude/claude-sonnet-5-5"]                  # deepseek: the author, skipped
    assert _chain(tmp_path, "feat/web-tasks", "-Reviewer", "claude", **env).stdout.split() == [
        "claude/claude-sonnet-5-5"]
    backend = _chain(tmp_path, "feat/backend-x", **env).stdout.split()     # its author: Claude
    assert not [spec for spec in backend if "claude" in spec]


@pytest.mark.skipif(POWERSHELL is None, reason="needs PowerShell")
def test_a_named_reviewer_with_no_model_left_fails(tmp_path: Path) -> None:
    """Both opencode entries are Claude models and are dropped: -Reviewer opencode must not
    fall back to a bare `opencode` (whatever model that would be), and an empty chain is an
    error, also for -ShowChain."""
    env = {"REVIEW_MODEL_WEB": "opencode/claude-sonnet-5-5",
           "REVIEW_MODEL_WEB_FALLBACK": "opencode/anthropic/claude-haiku-5-5"}
    assert _chain(tmp_path, "feat/web-x", **env).stdout.split() == [
        "coderabbit-cli", "gemini/gemini-3.8-flash", "groq/openai/gpt-oss-120b"]
    refused = _chain(tmp_path, "feat/web-x", "-Reviewer", "opencode", **env)
    assert refused.returncode == 1 and "no opencode model is left" in refused.stderr
    only_author = {"REVIEW_AUTHOR_MODEL_WEB": "gemini-3.8-flash"}
    shown = _chain(tmp_path, "feat/web-x", "-Reviewer", "gemini", **only_author)
    assert shown.returncode == 1 and shown.stdout.split() == []


@pytest.mark.skipif(POWERSHELL is None, reason="needs PowerShell")
def test_groq_comes_after_gemini_and_before_claude(tmp_path: Path) -> None:
    """Groq is tried only when opencode and Gemini failed; its model is GROQ_REVIEW_MODEL;
    `-Reviewer groq` runs it alone."""
    env = {"GROQ_REVIEW_MODEL": "qwen/qwen3.8-27b",
           "REVIEW_AUTHOR_MODEL_WEB": "opencode/deepseek-v4.1-flash-free"}
    chain = _chain(tmp_path, "feat/web-x", **env).stdout.split()
    assert chain[-3:] == ["gemini/gemini-3.8-flash", "groq/qwen/qwen3.8-27b",
                          "claude/claude-sonnet-5-5"]
    assert _chain(tmp_path, "feat/backend-x", "-Reviewer", "groq").stdout.split() == [
        "groq/openai/gpt-oss-120b"]
