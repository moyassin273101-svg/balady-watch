"""Splitting a diff into parts that fit a token budget, and merging the parts' reviews into
one round (scripts/review_groq.py; docs/REVIEW_GATE.md "Groq")."""
from __future__ import annotations

import re

CHARS_PER_TOKEN = 2.5            # conservative: code and Arabic text take more tokens per char
VERDICTS = ("approve", "approve with nits", "changes requested")   # mildest first
SEVERITY = re.compile(r"\[\s*(blocker|major|minor|nit)\s*\]", re.IGNORECASE)
_SECTION = re.compile(r"(?ims)^###\s*(Verdict|Findings|Notes)\s*$(.*?)(?=^###\s|\Z)")
_ITEM = re.compile(r"(?ms)^\s*\d+\.\s+(.*?)(?=^\s*\d+\.\s|\Z)")


def tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def _pieces(diff: str) -> list[str]:
    """The diff cut at file boundaries ("diff --git"), the git log lines first."""
    parts = re.split(r"(?m)^(?=diff --git )", diff)
    return [p for p in parts if p]


def _split_big(piece: str, limit: int) -> list[str]:
    """One file's diff over the limit: cut between lines (hunks stay in order), each part
    with the file's header so the reviewer knows the path; a huge line is cut too."""
    head, *hunks = re.split(r"(?m)^(?=@@ )", piece)
    if not hunks:
        head, hunks = "", [piece]
    room = max(200, limit - len(head))
    out: list[str] = []
    cur = ""
    for line in "".join(hunks).splitlines(keepends=True):
        while len(line) > room:
            if cur:
                out.append(head + cur)
                cur = ""
            out.append(head + line[:room])
            line = line[room:]
        if cur and len(cur) + len(line) > room:
            out.append(head + cur)
            cur = ""
        cur += line
    if cur:
        out.append(head + cur)
    return out


def split(diff: str, limit: int) -> list[str]:
    """Parts of at most `limit` characters, whole files together where they fit, in order.
    Every character of the diff is in exactly one part (headers are repeated, not lost)."""
    parts: list[str] = []
    cur = ""
    for piece in _pieces(diff):
        if len(piece) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.extend(_split_big(piece, limit))
        elif len(cur) + len(piece) > limit:
            parts.append(cur)
            cur = piece
        else:
            cur += piece
    if cur:
        parts.append(cur)
    return parts or [diff]


def parse(answer: str) -> tuple[str, list[str], list[str]] | None:
    """(verdict, findings, notes) of one part's answer; None when it is not in the shape."""
    found = {m.group(1).lower(): m.group(2).strip() for m in _SECTION.finditer(answer)}
    verdict = found.get("verdict", "").strip("` .\n").lower()
    verdict = next((v for v in reversed(VERDICTS) if v in verdict), "")
    if not verdict or "findings" not in found:
        return None
    text = found["findings"]
    items = [m.group(1).strip() for m in _ITEM.finditer(text)]
    if not items and not text.lower().startswith("none"):
        return None
    if any(not SEVERITY.search(i) for i in items):
        return None
    notes = [n.strip("-* ").strip() for n in found.get("notes", "").splitlines() if n.strip()]
    return verdict, items, notes


def merge(reviews: list[tuple[str, list[str], list[str]]]) -> str:
    """One round: the strictest verdict, every finding (most severe first), notes."""
    rank = {"blocker": 0, "major": 1, "minor": 2, "nit": 3}
    verdict = max((r[0] for r in reviews), key=VERDICTS.index)
    findings = [f for r in reviews for f in r[1]]
    findings.sort(key=lambda f: rank[SEVERITY.search(f).group(1).lower()])   # type: ignore[union-attr]
    notes = [f"Reviewed in {len(reviews)} part(s) of the diff (Groq token limit); every part "
             "was reviewed."] + [n for r in reviews for n in r[2]][:4]
    listing = "\n".join(f"{i}. {f}" for i, f in enumerate(findings, 1)) or "None."
    bullets = "\n".join(f"- {n}" for n in notes)
    return f"### Verdict\n{verdict}\n\n### Findings\n{listing}\n\n### Notes\n{bullets}\n"
