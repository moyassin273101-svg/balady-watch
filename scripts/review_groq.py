"""Groq reviewer for scripts/review.ps1: Groq's OpenAI-compatible chat API over HTTPS (httpx,
already a project dependency), key GROQ_API_KEY from env/.env/the Windows User environment.

Groq's free tier allows few tokens per minute (GROQ_REVIEW_TPM, 8000 for gpt-oss-120b), so
the diff is split into parts that fit (scripts/review_chunks.py). Each part goes with the
review instructions and the short project rules (scripts/review_rules_short.md), in order,
waiting between parts as Groq's x-ratelimit-* headers say (60 s without them). Every part
must be reviewed: a part that still fails after one retry fails the whole round (exit 3, the
chain moves on), and so does the 15-minute limit. The parts' answers become one round.

Exit codes: 0 review written to --out; 3 limit / unavailable / deadline; 4 no API key;
1 other error. The key is never printed.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_chunks import CHARS_PER_TOKEN, merge, parse, split  # noqa: E402
from review_gemini import ROOT, user_env  # noqa: E402

URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"     # Groq production model (docs/REVIEW_GATE.md)
TPM = 8000                                # tokens per minute of the tier (GROQ_REVIEW_TPM)
MAX_OUT = 2500                            # answer tokens (reasoning included) per part
SAFETY = 0.9                              # of the TPM, for the token estimate's error
DEADLINE = 15 * 60.0                      # seconds for the whole round
DEFAULT_WAIT = 60.0                       # between parts when Groq sends no headers
LIMIT_STATUS = {408, 413, 429}
RULES = Path(__file__).resolve().parent / "review_rules_short.md"
PART_NOTE = ("This is part {i} of {n} of the change; the other parts are reviewed "
             "separately. Report only problems visible in this part.")


class Failed(Exception):
    """A part could not be reviewed (code 3: limit/unavailable; 1: other)."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def api_key() -> str | None:
    key = os.environ.get("GROQ_API_KEY")
    if key:
        return key
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == "GROQ_API_KEY" and value.strip():
                return value.strip().strip('"').strip("'")
    return user_env("GROQ_API_KEY")


def tpm() -> int:
    try:
        return max(2000, int(os.environ.get("GROQ_REVIEW_TPM", TPM)))
    except ValueError:
        return TPM


def seconds(value: str | None) -> float | None:
    """Groq's durations: "2", "7.66s", "2m59.56s", "120ms"."""
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    total, found = 0.0, False
    for num, unit in re.findall(r"([\d.]+)(ms|h|m|s)", value):
        total += float(num) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
        found = True
    return total if found else None


def wait_after(headers: httpx.Headers | None, need: int) -> float:
    """How long to wait before a request of `need` tokens."""
    if headers is None:
        return DEFAULT_WAIT
    retry = seconds(headers.get("retry-after"))
    if retry is not None:
        return retry
    remaining = headers.get("x-ratelimit-remaining-tokens")
    reset = seconds(headers.get("x-ratelimit-reset-tokens"))
    if remaining is None or reset is None:
        return DEFAULT_WAIT
    try:
        return 0.0 if int(float(remaining)) >= need else reset + 1
    except ValueError:
        return DEFAULT_WAIT


def ask(http: httpx.Client, key: str, model: str, prompt: str
        ) -> tuple[tuple[str, list[str], list[str]] | None, Failed | None, httpx.Headers | None]:
    """One request: (parsed review, None, headers) or (None, why it failed, headers)."""
    body: dict[str, Any] = {"model": model, "temperature": 0.2, "max_completion_tokens": MAX_OUT,
                            "messages": [{"role": "user", "content": prompt}]}
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "medium"
    try:
        resp = http.post(URL, json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        return None, Failed(3, f"groq unavailable: {type(e).__name__}"), None
    if resp.status_code in LIMIT_STATUS or resp.status_code >= 500:
        return None, Failed(3, f"groq limit/unavailable: HTTP {resp.status_code}: "
                               f"{resp.text[:300]}"), resp.headers
    if resp.status_code != 200:
        return None, Failed(1, f"groq failed: HTTP {resp.status_code}: {resp.text[:300]}"), \
            resp.headers
    try:
        text = str(resp.json()["choices"][0]["message"]["content"] or "")
    except (ValueError, KeyError, IndexError, TypeError):
        text = ""
    parsed = parse(text)
    if parsed is None:
        return None, Failed(1, "groq returned a malformed or empty answer"), resp.headers
    return parsed, None, resp.headers


def prompts(instructions: str, diff: str, budget_tokens: int) -> list[str]:
    head = (instructions + "\n\nYou cannot run commands or open files: everything you need "
            "is below.\n\n===== Project rules (short form) =====\n"
            + RULES.read_text(encoding="utf-8")
            + "\n\n===== The change under review (git log + git diff) =====\n")
    room = int((budget_tokens - MAX_OUT) * CHARS_PER_TOKEN) - len(head) - 300
    if room < 1000:
        raise Failed(1, "GROQ_REVIEW_TPM is too small for the instructions and rules")
    parts = split(diff, room)
    n = len(parts)
    return [head + (PART_NOTE.format(i=i, n=n) + "\n\n" if n > 1 else "") + p
            for i, p in enumerate(parts, 1)]


def review(key: str, model: str, instructions: str, diff: str,
           client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
           clock: Callable[[], float] = time.monotonic) -> tuple[int, str]:
    """(exit code, one merged review or the reason it failed, without the key)."""
    start = clock()
    http = client or httpx.Client(timeout=300.0)
    try:
        todo = prompts(instructions, diff, int(tpm() * SAFETY))
        done: list[tuple[str, list[str], list[str]]] = []
        headers: httpx.Headers | None = httpx.Headers()      # nothing sent yet: no wait
        for i, prompt in enumerate(todo, 1):
            need = int(len(prompt) / CHARS_PER_TOKEN) + MAX_OUT
            for attempt in (1, 2):
                pause = 0.0 if (i == 1 and attempt == 1) else wait_after(headers, need)
                if clock() - start + pause > DEADLINE:
                    raise Failed(3, f"groq: {DEADLINE / 60:.0f}-minute limit reached at part "
                                    f"{i} of {len(todo)}")
                if pause:
                    sleep(pause)
                parsed, failed, headers = ask(http, key, model, prompt)
                if parsed is not None:
                    done.append(parsed)
                    break
                if attempt == 2 and failed is not None:
                    raise Failed(failed.code, f"part {i} of {len(todo)}: {failed}")
        return 0, merge(done)
    except Failed as f:
        return f.code, str(f)
    finally:
        if client is None:
            http.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True, type=Path)
    ap.add_argument("--diff", required=True, type=Path)
    ap.add_argument("--model", default=os.environ.get("GROQ_REVIEW_MODEL") or DEFAULT_MODEL)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    key = api_key()
    if not key:
        print("GROQ_API_KEY is not set (env, .env or the Windows User environment).",
              file=sys.stderr)
        return 4
    code, text = review(key, a.model, a.prompt.read_text(encoding="utf-8"),
                        a.diff.read_text(encoding="utf-8", errors="replace"))
    if code != 0:
        print(text.replace(key, "***"), file=sys.stderr)
        return code
    a.out.write_text(text, encoding="utf-8", newline="\n")   # LF on Windows too
    return 0


if __name__ == "__main__":
    sys.exit(main())
