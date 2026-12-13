"""Gemini reviewer for scripts/review.ps1 (google-genai SDK, key GEMINI_API_KEY from env/.env).

Gemini cannot open repo files, so the prompt carries the review instructions, the team rules
(AGENTS.md, CLAUDE.md, docs/CODE_RULES.md, docs/REVIEW_CHECKLIST.md) and the diff. Never sends .env or secrets.

Exit codes: 0 review written to --out; 3 quota/rate limit; 4 no API key; 1 other error.
The key is never printed.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTEXT_FILES = ("AGENTS.md", "CLAUDE.md", "docs/CODE_RULES.md", "docs/REVIEW_CHECKLIST.md")
LIMIT_MARKERS = ("429", "RESOURCE_EXHAUSTED", "quota", "rate limit", "Rate limit")


def user_env(name: str) -> str | None:
    r"""A Windows User environment variable as stored now (HKCU\Environment), so a key set
    after this shell started is still found. None elsewhere or when unset."""
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            value, _ = winreg.QueryValueEx(k, name)
    except OSError:
        return None
    return str(value) or None


def api_key() -> str | None:
    """Process env, then this worktree's .env, then the Windows User environment.
    Keys are never copied between worktrees."""
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == "GEMINI_API_KEY" and value.strip():
                return value.strip().strip('"').strip("'")
    return user_env("GEMINI_API_KEY")


def build_prompt(instructions: str, diff: str) -> str:
    parts = [instructions,
             "You cannot run commands or open files: everything you need is below."]
    for rel in CONTEXT_FILES:
        parts.append(f"===== {rel} =====\n{(ROOT / rel).read_text(encoding='utf-8')}")
    parts.append(f"===== The change under review (git log + git diff) =====\n{diff}")
    return "\n\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True, type=Path)
    ap.add_argument("--diff", required=True, type=Path)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    key = api_key()
    if not key:
        print("GEMINI_API_KEY is not set (env, .env or the Windows User environment).", file=sys.stderr)
        return 4
    prompt = build_prompt(a.prompt.read_text(encoding="utf-8"),
                          a.diff.read_text(encoding="utf-8", errors="replace"))
    try:
        from google import genai
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(model=a.model, contents=prompt)
        text = (resp.text or "").strip()
    except Exception as e:                       # SDK errors vary; classify by message
        msg = str(e).replace(key, "***")
        print(f"gemini failed: {type(e).__name__}: {msg[:500]}", file=sys.stderr)
        return 3 if any(m in msg for m in LIMIT_MARKERS) else 1
    if not text:
        print("gemini returned an empty answer.", file=sys.stderr)
        return 1
    a.out.write_text(text + "\n", encoding="utf-8", newline="\n")   # LF on Windows too
    return 0


if __name__ == "__main__":
    sys.exit(main())
