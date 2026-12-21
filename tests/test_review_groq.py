"""scripts/review_groq.py: the Groq reviewer of review.ps1. The HTTP call is mocked (httpx
MockTransport): no network."""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_groq  # noqa: E402

KEY = "gsk_TESTKEY_never_printed"


def _client(status: int, body: object = None, text: str | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL(review_groq.URL)
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        if text is not None:
            return httpx.Response(status, text=text)
        return httpx.Response(status, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def _answer(content: object) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def test_ok() -> None:
    assert review_groq.review(KEY, "m", "p", _client(200, _answer(" ### Verdict\napprove "))) == (
        0, "### Verdict\napprove")


@pytest.mark.parametrize("status", [429, 413, 500, 503])
def test_limit_or_unavailable_moves_the_chain_on(status: int) -> None:
    code, text = review_groq.review(KEY, "m", "p", _client(status, text="busy"))
    assert code == 3 and str(status) in text


def test_a_network_error_is_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")
    client = httpx.Client(transport=httpx.MockTransport(boom))
    assert review_groq.review(KEY, "m", "p", client)[0] == 3


@pytest.mark.parametrize("body", [{"choices": []}, {"x": 1}, _answer(""), _answer(None), [1]])
def test_a_malformed_or_empty_answer_is_an_error(body: object) -> None:
    assert review_groq.review(KEY, "m", "p", _client(200, body))[0] == 1
    assert review_groq.review(KEY, "m", "p", _client(200, text="not json"))[0] == 1


def test_a_400_is_an_error_not_a_limit() -> None:
    assert review_groq.review(KEY, "m", "p", _client(400, text="bad model"))[0] == 1


def test_an_oversized_diff_is_cut_with_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    assert review_groq.cut("abc", 10) == "abc"
    cut = review_groq.cut("x" * 5000, 1000)
    assert cut.startswith("x" * 1000) and "x" * 1001 not in cut
    assert "cut at 1000 of 5000 characters" in cut
    monkeypatch.setenv("GROQ_REVIEW_MAX_CHARS", "2000")
    assert review_groq.max_chars() == 2000
    monkeypatch.setenv("GROQ_REVIEW_MAX_CHARS", "nope")
    assert review_groq.max_chars() == review_groq.MAX_CHARS


def _files(tmp_path: Path) -> list[str]:
    (tmp_path / "prompt.md").write_text("review", encoding="utf-8")
    (tmp_path / "d.diff").write_text("diff", encoding="utf-8")
    return ["review_groq.py", "--prompt", str(tmp_path / "prompt.md"), "--diff",
            str(tmp_path / "d.diff"), "--out", str(tmp_path / "out.md")]


def test_main_without_a_key_exits_4(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                     capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(review_groq, "api_key", lambda: None)
    monkeypatch.setattr(sys, "argv", _files(tmp_path))
    assert review_groq.main() == 4 and "GROQ_API_KEY is not set" in capsys.readouterr().err


def test_main_never_prints_the_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                   capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(review_groq, "api_key", lambda: KEY)
    monkeypatch.setattr(review_groq, "build_prompt", lambda i, d: i + d)
    monkeypatch.setattr(review_groq, "review",
                        lambda key, model, prompt: (3, f"HTTP 429: invalid key {key}"))
    monkeypatch.setattr(sys, "argv", _files(tmp_path))
    assert review_groq.main() == 3
    err = capsys.readouterr().err
    assert KEY not in err and "***" in err


def test_main_writes_the_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}
    monkeypatch.setattr(review_groq, "api_key", lambda: KEY)
    monkeypatch.setattr(review_groq, "build_prompt", lambda i, d: i + d)

    def fake(key: str, model: str, prompt: str) -> tuple[int, str]:
        seen.update(model=model, prompt=prompt)
        return 0, "### Verdict\napprove"
    monkeypatch.setattr(review_groq, "review", fake)
    monkeypatch.delenv("GROQ_REVIEW_MODEL", raising=False)
    monkeypatch.setattr(sys, "argv", _files(tmp_path))
    assert review_groq.main() == 0
    assert (tmp_path / "out.md").read_bytes() == b"### Verdict\napprove\n"
    assert seen == {"model": review_groq.DEFAULT_MODEL, "prompt": "reviewdiff"}


def test_the_key_comes_from_env_then_dotenv(tmp_path: Path,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(review_groq, "ROOT", tmp_path)
    monkeypatch.setattr(review_groq, "user_env", lambda name: None)
    assert review_groq.api_key() is None
    (tmp_path / ".env").write_text('GROQ_API_KEY="from-dotenv"\n', encoding="utf-8")
    assert review_groq.api_key() == "from-dotenv"
    monkeypatch.setenv("GROQ_API_KEY", "from-env")
    assert review_groq.api_key() == "from-env"


def test_the_gate_counts_a_groq_round_as_independent() -> None:
    import review_gate
    assert "groq" in review_gate.INDEPENDENT
