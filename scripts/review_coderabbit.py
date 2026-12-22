"""CodeRabbit CLI reviewer for scripts/review.ps1 (the owner installs and signs in to the CLI;
this script never runs `auth login`/`logout` and never reads its credentials).

1. Pre-checks (read-only): `coderabbit --version`, `coderabbit auth status --agent`.
2. `coderabbit review --agent --fresh --base <base> -c AGENTS.md CLAUDE.md
   docs/REVIEW_CHECKLIST.md` in the repository root: the whole branch against the merge
   base, without reusing a local checkpoint, with the project rules as instructions.
3. Its NDJSON findings become a review in the shape of scripts/review_prompt.md, with the
   severities mapped by SEVERITY (docs/REVIEW_GATE.md "CodeRabbit CLI").

Exit codes (review.ps1 moves to the next reviewer on anything but 0; never a pass):
0 review written to --out; 3 rate / plan limit; 4 CLI not installed; 5 not signed in;
6 timeout; 7 incomplete (skipped files, skipped review, no completion); 1 other error.
Nothing printed carries a token, a key or the CLI's account details.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RULES = ("AGENTS.md", "CLAUDE.md", "docs/REVIEW_CHECKLIST.md")
NAME = "coderabbit-cli"
OK, ERROR, LIMIT, MISSING, SIGNED_OUT, TIMEOUT, INCOMPLETE = 0, 1, 3, 4, 5, 6, 7
# CodeRabbit severity -> the gate's. Anything it calls critical / high is a blocker or
# major; a security finding is at least major.
SEVERITY = {"critical": "blocker", "high": "major", "major": "major", "minor": "minor",
            "trivial": "nit", "info": "nit", "none": "nit"}
ORDER = ("blocker", "major", "minor", "nit")
# A security finding, by its category or its words (the finding format has no required
# security field): promoted to at least major.
SECURITY = re.compile(
    r"(?i)security|vulnerab|exploit|injection|\bxss\b|cross.site|\bcsrf\b|\bssrf\b|"
    r"\bidor\b|\bbola\b|\brce\b|remote code|path traversal|directory traversal|"
    r"auth\w* bypass|bypass\w* (?:auth|authori[sz]ation|the guard|scope)|privilege escalation|"
    r"unauthori[sz]ed|cross.tenant|tenant leak|secret|credential|token leak|leaks? (?:a |the )?"
    r"(?:token|key|password)|plain.?text password|hard.?coded (?:key|password|token)|"
    r"(?:token|key|password|secret)s? (?:is |are )?(?:logged|printed|exposed|leaked)|"
    r"deserializ|open redirect|\bcve-\d")
# Files whose review may be skipped: generated outputs, the review records, docs images.
GENERATED = re.compile(r"(^|/)(openapi\.json|api\.d\.ts|[^/]+\.gen\.ts|pnpm-lock\.yaml|"
                       r"package-lock\.json|uv\.lock|poetry\.lock)$|^reviews/|"
                       # Images under docs/ (screenshots): CodeRabbit does not review images.
                       r"^docs/.+\.(?i:png|jpe?g|gif|webp|svg)$")
LIMIT_TEXT = re.compile(r"(?i)rate.?limit|usage limit|quota|too many requests|\b429\b|"
                        r"plan limit|upgrade your plan|exceed\w* .{0,40}limit|credits?")
SECRET = re.compile(r"(?i)(\b(?:token|api[_-]?key|key|secret|password|authorization)\b"
                    r"[\"']?\s*[:=]\s*[\"']?)([^\s\"',}]+)")
BEARER = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}")


def redact(text: str) -> str:
    """No token or key value leaves this script."""
    return SECRET.sub(r"\1***", BEARER.sub(r"\1 ***", text))


def say(message: str) -> None:
    print(redact(message)[:600], file=sys.stderr)


def find_cli() -> str | None:
    """`coderabbit` or `cr` on PATH, else the Windows installer's default location."""
    for name in ("coderabbit", "cr"):
        found = shutil.which(name)
        if found:
            return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        default = Path(local) / "Programs" / "coderabbit" / "coderabbit.exe"
        if default.is_file():
            return str(default)
    return None


def run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, check=False)


def events(stdout: str) -> list[dict[str, Any]]:
    out = []
    for line in stdout.splitlines():
        line = line.strip().lstrip("﻿")
        if line.startswith("{"):
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                out.append(item)
    return out


def signed_in(cli: str) -> bool | None:
    """True / False from `auth status --agent`; None when the answer is not readable."""
    try:
        res = run([cli, "auth", "status", "--agent"], 60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    for item in events(res.stdout):
        if "authenticated" in item:
            return item.get("authenticated") is True
    return None


@dataclass
class Finding:
    severity: str
    where: str
    text: str
    fix: str


def finding(item: dict[str, Any]) -> Finding | None:
    """A finding event as a gate finding; None for other events. A severity outside the
    table is never dropped: it counts as major (fail closed)."""
    if item.get("type") != "finding" and "severity" not in item:
        return None
    raw = str(item.get("severity") or "").lower()
    severity = SEVERITY.get(raw, "major")
    blob = " ".join(str(item.get(k) or "") for k in ("category", "type", "title", "comment"))
    if SECURITY.search(blob) and ORDER.index(severity) > 1:
        severity = "major"
    where = str(item.get("fileName") or item.get("file") or "?")
    line = item.get("line") or item.get("startLine") or item.get("lineNumber")
    if line:
        where += f":{line}"
    # The comment carries the problem and its fix; codegenInstructions is a fixed preamble
    # for coding agents, not part of the finding.
    text = " ".join(str(item.get("comment") or item.get("title") or "").split())
    return Finding(severity, where, redact(text)[:1200], "")


def file_list(value: object) -> list[str] | None:
    """A list of paths, also when the CLI sends it as the text of a list."""
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return None
    if isinstance(value, list | tuple):
        return [str(v).replace("\\", "/") for v in value]
    return None


def diff_files(base: str) -> list[str]:
    # -z: the paths as they are (no quoting of unusual names), NUL-separated.
    res = run(["git", "diff", "--name-only", "-z", f"{base}...HEAD", "--", ".",
               ":(exclude)reviews"], 120)
    if res.returncode != 0:
        raise RuntimeError("git diff failed: the reviewed files cannot be checked")
    return [f for f in res.stdout.split("\0") if f.strip()]


def unreviewed(base: str, complete: dict[str, Any], items: list[dict[str, Any]]) -> list[str]:
    """Changed files the CLI did not review: the diff minus `reviewedFiles` when it sends
    them, plus any file it names as skipped."""
    out = skipped_files(items)
    reviewed = file_list(complete.get("reviewedFiles"))
    if reviewed is not None:
        seen = set(reviewed)
        out += [f for f in diff_files(base) if f not in seen]
    return list(dict.fromkeys(out))


def skipped_files(items: list[dict[str, Any]]) -> list[str]:
    """Files the CLI says it did not review (any list under a key naming a skip)."""
    files: list[str] = []
    for item in items:
        for key, value in item.items():
            if "skip" in key.lower() and isinstance(value, list):
                files += [str(v.get("fileName") or v.get("file") or v) if isinstance(v, dict)
                          else str(v) for v in value]
    return files


def body(found: list[Finding], version: str, skipped: list[str]) -> str:
    found = sorted(found, key=lambda f: ORDER.index(f.severity))
    if any(f.severity in ("blocker", "major") for f in found):
        verdict = "changes requested"
    else:
        verdict = "approve with nits" if found else "approve"
    lines = ["### Verdict", verdict, "", "### Findings"]
    if not found:
        lines.append("None.")
    for i, f in enumerate(found, 1):
        lines.append(f"{i}. **[{f.severity}]** {f.where} — rule coderabbit: {f.text}"
                     + (f" Fix: {f.fix}" if f.fix else ""))
    lines += ["", "### Notes", f"- Reviewed by the CodeRabbit CLI {version} (`review --agent "
              "--fresh --base`, project rules passed with `-c`); severities mapped as in "
              "docs/REVIEW_GATE.md."]
    if skipped:
        lines.append("- Generated files not reviewed: " + ", ".join(skipped[:20]))
    return "\n".join(lines) + "\n"


def review(cli: str, base: str, timeout: float, version: str = "?") -> tuple[int, str]:
    """(exit code, review body or the reason)."""
    cmd = [cli, "review", "--agent", "--fresh", "--base", base, "-c", *RULES]
    try:
        res = run(cmd, timeout)
    except subprocess.TimeoutExpired:
        return TIMEOUT, f"no answer within {timeout / 60:.0f} min"
    items = events(res.stdout)
    for item in items:
        kind, status = str(item.get("type") or ""), str(item.get("status") or "")
        message = str(item.get("message") or item.get("error") or "")
        if status == "awaiting_confirmation" or (kind == "error" and LIMIT_TEXT.search(message)):
            return LIMIT, "rate or plan limit (paid continuation is never used)"
        if kind == "error":
            return ERROR, f"coderabbit error: {message}"
    complete = [i for i in items if i.get("type") == "complete"]
    if not complete:
        text = res.stderr + res.stdout
        if LIMIT_TEXT.search(text):
            return LIMIT, "rate or plan limit"
        return INCOMPLETE, f"the review did not complete (exit {res.returncode})"
    last = complete[-1]
    if str(last.get("status") or "") == "review_skipped":
        return INCOMPLETE, "coderabbit skipped the review"
    # completed_with_warnings is fine when no file is left unreviewed (checked below).
    outcome = str(last.get("outcome") or "completed")
    if outcome not in ("completed", "completed_with_warnings") or res.returncode != 0:
        return INCOMPLETE, (f"the review did not succeed (outcome {last.get('outcome')}, "
                            f"exit {res.returncode})")
    left = last.get("unreviewedFileCount")
    if isinstance(left, int) and left > 0 and file_list(last.get("reviewedFiles")) is None:
        return INCOMPLETE, f"{left} file(s) not reviewed, and the CLI did not say which"
    try:
        skipped = unreviewed(base, complete[-1], items)
    except RuntimeError as e:
        return INCOMPLETE, str(e)
    missing = [f for f in skipped if not GENERATED.search(f.replace("\\", "/"))]
    if missing:
        return INCOMPLETE, "files not reviewed: " + ", ".join(missing[:20])
    found = [f for f in (finding(i) for i in items) if f is not None]
    return OK, body(found, version, skipped)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--timeout-min", type=float,
                    default=float(os.environ.get("REVIEW_CODERABBIT_TIMEOUT_MIN") or 30))
    a = ap.parse_args()
    cli = find_cli()
    if cli is None:
        say("coderabbit CLI not installed (coderabbit / cr not on PATH)")
        return MISSING
    try:
        version = run([cli, "--version"], 60)
    except (OSError, subprocess.TimeoutExpired) as e:
        say(f"coderabbit --version failed: {type(e).__name__}")
        return ERROR
    if version.returncode != 0:
        say("coderabbit --version failed")
        return ERROR
    state = signed_in(cli)
    if state is not True:
        say("coderabbit CLI is not signed in (the owner signs in; agents never do)"
            if state is False else "coderabbit auth status was not readable")
        return SIGNED_OUT
    code, text = review(cli, a.base, a.timeout_min * 60, version.stdout.strip() or "?")
    if code != OK:
        say(text)
        return code
    a.out.write_text(text, encoding="utf-8", newline="\n")
    return OK


if __name__ == "__main__":
    sys.exit(main())
