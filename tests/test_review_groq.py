"""scripts/review_groq.py and review_chunks.py: the Groq reviewer splits the diff under the
token limit, waits as Groq's headers say, and fails the round when any part fails. The HTTP
call is mocked (httpx.MockTransport) and the clock is fake: no network, no real waiting."""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_chunks  # noqa: E402
import review_groq  # noqa: E402

KEY = "gsk_TESTKEY_never_printed"
OK = "### Verdict\napprove\n\n### Findings\nNone.\n\n### Notes\n- fine"
NIT = ("### Verdict\napprove with nits\n\n### Findings\n1. **[nit]** a.py:1 — rule 7.1: x. "
       "Fix: y.\n\n### Notes\n- part note")
MAJOR = ("### Verdict\nchanges requested\n\n### Findings\n1. **[major]** b.py:2 — rule 3.1: "
         "no tenant filter. Fix: filter.")
HEADERS = {"x-ratelimit-remaining-tokens": "100", "x-ratelimit-reset-tokens": "7.5s"}


def _file(name: str, lines: int) -> str:
    body = "".join(f"+line {i} of {name}\n" for i in range(lines))
    return f"diff --git a/{name} b/{name}\n--- a/{name}\n+++ b/{name}\n@@ -0,0 +1 @@\n{body}"


class Fake:
    """Answers from a list (text → 200; int → that status), records prompts and sleeps."""

    def __init__(self, answers: list[str | int], headers: dict[str, str] | None = None) -> None:
        self.answers, self.headers = list(answers), headers
        self.prompts: list[str] = []
        self.sleeps: list[float] = []
        self.now = 0.0

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        self.prompts.append(json.loads(request.content)["messages"][0]["content"])
        a = self.answers.pop(0)
        h = self.headers or {}
        if isinstance(a, int):
            return httpx.Response(a, text="busy", headers=h)
        return httpx.Response(200, json={"choices": [{"message": {"content": a}}]}, headers=h)

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.now += s

    def run(self, diff: str, tpm: int = 8000) -> tuple[int, str]:
        client = httpx.Client(transport=httpx.MockTransport(self.handler))
        old = review_groq.tpm
        review_groq.tpm = lambda: tpm                        # type: ignore[assignment]
        try:
            return review_groq.review(KEY, "openai/gpt-oss-120b", "Review.", diff, client,
                                      sleep=self.sleep, clock=lambda: self.now)
        finally:
            review_groq.tpm = old                            # type: ignore[assignment]


BIG = "abc123 commit\n" + "".join(_file(f"f{i}.py", 400) for i in range(6))   # ~50K chars


def test_a_small_diff_is_sent_once_with_the_short_rules() -> None:
    fake = Fake([OK])
    assert fake.run(_file("a.py", 5)) == (0, review_chunks.merge([review_chunks.parse(OK)]))  # type: ignore[list-item]
    assert len(fake.prompts) == 1 and fake.sleeps == []
    assert "Project rules (short form)" in fake.prompts[0] and "part 1 of" not in fake.prompts[0]


def test_split_keeps_every_line_in_order_under_the_limit() -> None:
    parts = review_chunks.split(BIG, 5000)
    assert len(parts) > 1 and all(len(p) <= 5000 for p in parts)
    lines = [ln for p in parts for ln in p.splitlines() if ln.startswith("+line")]
    assert lines == [ln for ln in BIG.splitlines() if ln.startswith("+line")]
    one_file = review_chunks.split(_file("huge.py", 400), 3000)      # one file over the limit
    assert len(one_file) > 1 and all(p.startswith("diff --git a/huge.py") for p in one_file)
    assert review_chunks.split("x" * 7000, 3000) == ["x" * 3000, "x" * 3000, "x" * 1000]


def test_a_big_diff_goes_in_parts_under_the_tpm_and_merges_into_one_round() -> None:
    fake = Fake([NIT, OK, MAJOR] + [OK] * 20, HEADERS)
    code, text = fake.run(BIG)
    n = len(fake.prompts)
    assert code == 0 and n > 1
    assert all(review_chunks.tokens(p) + review_groq.MAX_OUT <= 8000 for p in fake.prompts)
    assert all(f"part {i} of {n}" in p for i, p in enumerate(fake.prompts, 1))
    assert all("Project rules (short form)" in p for p in fake.prompts)
    assert text.startswith("### Verdict\nchanges requested")          # the strictest verdict
    assert text.index("[major]") < text.index("[nit]")                # most severe first
    assert f"Reviewed in {n} part(s)" in text
    assert review_chunks.parse(text) is not None                      # the gate can read it


def test_waits_follow_the_rate_limit_headers_or_60_seconds() -> None:
    fake = Fake([OK] * 20, HEADERS)                    # few tokens left: wait for the reset
    fake.run(BIG)
    assert fake.sleeps == [8.5] * (len(fake.prompts) - 1)
    plenty = Fake([OK] * 20, {"x-ratelimit-remaining-tokens": "99999",
                              "x-ratelimit-reset-tokens": "1m2s"})
    plenty.run(BIG)
    assert plenty.sleeps == []
    bare = Fake([OK] * 20)                              # no headers at all
    bare.run(BIG)
    assert bare.sleeps == [60.0] * (len(bare.prompts) - 1)
    assert review_groq.seconds("2m59.56s") == pytest.approx(179.56)
    assert review_groq.seconds("120ms") == pytest.approx(0.12)


def test_a_failed_part_is_retried_once_after_retry_after() -> None:
    fake = Fake([OK, 429, OK] + [OK] * 20, {**HEADERS, "retry-after": "3"})
    code, _ = fake.run(BIG)
    assert code == 0 and fake.sleeps[:2] == [3.0, 3.0]


@pytest.mark.parametrize(("second", "code"), [(429, 3), (503, 3), (413, 3), ("garbage", 1)])
def test_a_part_that_fails_twice_fails_the_whole_round(second: str | int, code: int) -> None:
    fake = Fake([OK, second, second, OK, OK, OK, OK])
    result = fake.run(BIG)
    assert result[0] == code and "part 2 of" in result[1]
    assert len(fake.prompts) == 3                       # nothing sent after the failed part


def test_the_round_stops_at_15_minutes() -> None:
    fake = Fake([OK] * 40)
    code, text = fake.run(BIG * 3)                      # ~23 parts, 60 s apart
    assert code == 3 and "15-minute limit" in text
    assert fake.now <= review_groq.DEADLINE


def test_a_network_error_counts_as_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")
    client = httpx.Client(transport=httpx.MockTransport(boom))
    code, _ = review_groq.review(KEY, "m", "Review.", "diff", client, sleep=lambda s: None)
    assert code == 3


def test_parse_refuses_an_answer_the_gate_could_not_read() -> None:
    assert review_chunks.parse("hello") is None
    assert review_chunks.parse("### Verdict\napprove\n\n### Findings\n1. no tag") is None
    assert review_chunks.parse(OK) == ("approve", [], ["fine"])


def _argv(tmp_path: Path) -> list[str]:
    (tmp_path / "p.md").write_text("Review.", encoding="utf-8")
    (tmp_path / "d.diff").write_text("diff", encoding="utf-8")
    return ["review_groq.py", "--prompt", str(tmp_path / "p.md"), "--diff",
            str(tmp_path / "d.diff"), "--out", str(tmp_path / "out.md")]


def _main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str | None,
          result: Callable[..., tuple[int, str]]) -> int:
    monkeypatch.setattr(review_groq, "api_key", lambda: key)
    monkeypatch.setattr(review_groq, "review", result)
    monkeypatch.setattr(sys, "argv", _argv(tmp_path))
    return review_groq.main()


def test_main_exit_codes_and_the_key_is_never_printed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert _main(tmp_path, monkeypatch, None, lambda *a: (0, "")) == 4
    assert "GROQ_API_KEY is not set" in capsys.readouterr().err
    assert _main(tmp_path, monkeypatch, KEY, lambda k, *a: (3, f"429 bad key {k}")) == 3
    err = capsys.readouterr().err
    assert KEY not in err and "***" in err
    assert _main(tmp_path, monkeypatch, KEY, lambda *a: (0, OK + "\n")) == 0
    assert (tmp_path / "out.md").read_bytes() == (OK + "\n").encode()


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
