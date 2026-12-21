"""Groq reviewer for scripts/review.ps1: Groq's OpenAI-compatible chat API over HTTPS (httpx,
already a project dependency), key GROQ_API_KEY from env/.env/the Windows User environment.

Like review_gemini.py, the model cannot open repo files: the prompt carries the review
instructions, the team rules and the diff (never .env or secrets). A diff longer than
GROQ_REVIEW_MAX_CHARS is cut, and the prompt says so.

Exit codes: 0 review written to --out; 3 rate limit / quota / unavailable (429, 413, 5xx,
network); 4 no API key; 1 other error (malformed or empty answer). The key is never printed.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_gemini import ROOT, build_prompt, user_env  # noqa: E402

URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"     # Groq production model, 131K context (docs/REVIEW_GATE.md)
MAX_CHARS = 200_000                        # diff characters sent (GROQ_REVIEW_MAX_CHARS)
TIMEOUT = 600.0
LIMIT_STATUS = {408, 413, 429}             # 413: request too large for the tier's token limit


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


def max_chars() -> int:
    try:
        return max(1_000, int(os.environ.get("GROQ_REVIEW_MAX_CHARS", MAX_CHARS)))
    except ValueError:
        return MAX_CHARS


def cut(diff: str, limit: int) -> str:
    if len(diff) <= limit:
        return diff
    return (diff[:limit] + f"\n\n[NOTE: the diff was cut at {limit} of {len(diff)} characters "
            "for the reviewer's size limit. Review what is shown and say in Notes that the "
            "rest was not reviewed.]\n")


def review(key: str, model: str, prompt: str,
           client: httpx.Client | None = None) -> tuple[int, str]:
    """(exit code, review text or error message without the key)."""
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2}
    http = client or httpx.Client(timeout=TIMEOUT)
    try:
        resp = http.post(URL, json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        return 3, f"groq unavailable: {type(e).__name__}"
    finally:
        if client is None:
            http.close()
    if resp.status_code in LIMIT_STATUS or resp.status_code >= 500:
        return 3, f"groq limit/unavailable: HTTP {resp.status_code}: {resp.text[:300]}"
    if resp.status_code != 200:
        return 1, f"groq failed: HTTP {resp.status_code}: {resp.text[:300]}"
    try:
        data: Any = resp.json()
        text = str(data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        return 1, "groq returned a malformed answer"
    if not text:
        return 1, "groq returned an empty answer"
    return 0, text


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
    diff = cut(a.diff.read_text(encoding="utf-8", errors="replace"), max_chars())
    code, text = review(key, a.model, build_prompt(a.prompt.read_text(encoding="utf-8"), diff))
    if code != 0:
        print(text.replace(key, "***"), file=sys.stderr)
        return code
    a.out.write_text(text + "\n", encoding="utf-8", newline="\n")   # LF on Windows too
    return 0


if __name__ == "__main__":
    sys.exit(main())
