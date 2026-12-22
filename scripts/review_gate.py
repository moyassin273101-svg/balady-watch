"""Pre-push review gate (AGENTS.md "Review gate"). Called by .githooks/pre-push.

For every branch being pushed, the commits must be covered by an independent review recorded
in `reviews/<branch>.md` (written by scripts/review.ps1) inside the pushed commit:

- pushing to `main` is refused;
- the review file must exist and its last round must come from an independent reviewer
  (coderabbit-cli, opencode, gemini, groq, claude or codex; never an author "self-check") or be an **owner
  approval** (`scripts/review.ps1 -OwnerApprove -Reason ...`, run by the owner in an
  interactive terminal: a person's sign-off, not an AI review, and labelled as such in CI);
- the reviewed commit must be in the pushed history, and every later commit may only touch
  `reviews/` (any code commit after the review needs a new round);
- the last round must have no `blocker` / `major` finding (`minor` and `nit` do not block).

When the review is missing or stale and the branch being pushed is checked out with a clean
tree, the gate runs scripts/review.ps1 itself. If the reviewer fails, the push is refused
with the reason. If it succeeds, the push is still refused until the new round is committed.

Exit code 0 = push allowed; 1 = refused (reasons on stderr).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

ZERO = "0" * 40
PROTECTED = "refs/heads/main"
INDEPENDENT = ("coderabbit-cli", "opencode", "gemini", "groq", "claude", "codex")
OWNER = "owner"                  # owner approval round (review.ps1 -OwnerApprove)
ACCEPTED = (*INDEPENDENT, OWNER)
BLOCKING = ("blocker", "major")

ROUND_RE = re.compile(r"(?m)^## Round (\d+)\s*$")
# A reviewer line that was split (e.g. a stray CR in an older file) still reads as one line,
# but the match never crosses a blank line: a damaged line cannot borrow an anchor from the
# findings below it (it falls back to reviewer "?", which the gate refuses).
REVIEWER_RE = re.compile(r"(?m)^_Reviewer: (\S+)(?:[^\n]|\n(?!\s*\n))*? - \S+?\.\.\."
                         r"([0-9a-f]{7,40}) on ")
FINDINGS_RE = re.compile(r"(?ims)^#{2,4}\s*Findings\s*$(.*?)(?=^#{1,4}\s|\Z)")
SEVERITY_RE = re.compile(r"\[\s*(blocker|major|minor|nit)\s*\]", re.IGNORECASE)
ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+(.*)$")
SIGNER_RE = re.compile(r"[^<>\n]+ <[^<>@\s]+@[^<>\s]+>")
REASON_RE = re.compile(r"(?ms)^### Reason\s*$(.*?)(?=^#{1,4}\s|\Z)")


class GateError(Exception):
    """A refused push; the message tells the author what to do."""


@dataclass(frozen=True)
class Round:
    number: int
    reviewer: str
    reviewed_sha: str
    blocking: list[str]
    unparsed: list[str]          # finding items with no recognisable severity
    who: str = ""                # reviewer line, in parentheses up to "; " (model or signer)
    reason: str = ""             # owner approval: the owner's reason


def git(*args: str, cwd: Path | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", check=False)
    if check and r.returncode != 0:
        raise GateError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def review_path(branch: str) -> str:
    return "reviews/" + branch.replace("/", "-") + ".md"


def parse_findings(body: str) -> tuple[list[str], list[str]]:
    """(blocking, unparsed) items of a round's Findings section. Fails closed: a missing
    section, or one that is neither "None." nor a list whose every item carries a severity
    tag, comes back as unparsed. Tags are matched case-insensitively in any list style."""
    section = FINDINGS_RE.search(body)
    if section is None:
        return [], ["no '### Findings' section"]
    lines = [ln for ln in section.group(1).splitlines() if ln.strip()]
    if not lines:
        return [], ["empty '### Findings' section"]
    if len(lines) == 1 and lines[0].strip().strip("*_ ").rstrip(".").lower() == "none":
        return [], []
    blocking, unparsed, items = [], [], 0
    for ln in lines:
        item = ITEM_RE.match(ln)
        if item is None:
            continue                     # continuation line of the previous item
        items += 1
        tag = SEVERITY_RE.search(item.group(1))
        if tag is None:
            unparsed.append(item.group(1).strip()[:120])
        elif tag.group(1).lower() in BLOCKING:
            blocking.append(item.group(1).strip()[:300])
    if items == 0:
        unparsed.append(lines[0].strip()[:120])
    return blocking, unparsed


def parse_rounds(text: str) -> list[Round]:
    """Rounds of a review file, in order. A round without a reviewer line is kept with
    reviewer "?" so the gate refuses it rather than skipping it."""
    marks = list(ROUND_RE.finditer(text))
    rounds = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end]
        who = REVIEWER_RE.search(body)
        blocking, unparsed = parse_findings(body)
        detail = re.search(r"\(([^;)\n]*)", who.group(0)) if who else None
        reason = REASON_RE.search(body)
        rounds.append(Round(int(m.group(1)), who.group(1) if who else "?",
                            who.group(2) if who else "", blocking, unparsed,
                            detail.group(1).strip() if detail else "",
                            reason.group(1).strip() if reason else ""))
    return rounds


def base_of(sha: str, cwd: Path | None) -> str:
    for ref in ("origin/main", "main"):
        if git("rev-parse", "--verify", "--quiet", ref, cwd=cwd, check=False).strip():
            return git("merge-base", sha, ref, cwd=cwd).strip()
    raise GateError("cannot find main or origin/main to compare against")


def changed_outside_reviews(commit: str, cwd: Path | None) -> bool:
    """True if the commit changes anything outside reviews/. For a merge, only the edits that
    match no parent (conflict resolutions) count: --cc lists exactly those files."""
    is_merge = len(git("rev-list", "--parents", "-n", "1", commit, cwd=cwd).split()) > 2
    opts = ["--cc"] if is_merge else ["--root"]
    files = git("diff-tree", *opts, "--no-commit-id", "--name-only", "-r", commit,
                cwd=cwd).split()
    return any(not f.startswith("reviews/") for f in files)


def _subject(commit: str, cwd: Path | None) -> str:
    return git("log", "-1", "--format=%s", commit, cwd=cwd).strip()[:72]


def check_branch(branch: str, sha: str, cwd: Path | None = None) -> Round | None:
    """Raise GateError if `sha` may not be pushed as `branch`; else the round that covers
    it (None when the branch has nothing new compared to main)."""
    base = base_of(sha, cwd)
    if not git("rev-list", f"{base}..{sha}", cwd=cwd).split():
        return None                               # nothing new compared to main
    path = review_path(branch)
    shown = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=cwd, capture_output=True,
                           text=True, encoding="utf-8", check=False)
    if shown.returncode != 0:
        raise GateError(f"no independent review: {path} is not in the pushed commit.")
    rounds = parse_rounds(shown.stdout)
    if not rounds:
        raise GateError(f"{path} has no review round.")
    last = rounds[-1]
    if last.reviewer not in ACCEPTED:
        raise GateError(f"round {last.number} in {path} is by '{last.reviewer}', not an "
                        f"independent reviewer ({', '.join(INDEPENDENT)}) or an owner "
                        "approval.")
    if last.reviewer == OWNER and not (SIGNER_RE.fullmatch(last.who) and last.reason):
        raise GateError(f"round {last.number} in {path} is an owner approval without a "
                        "signer (Name <email>) or a '### Reason': only "
                        "scripts/review.ps1 -OwnerApprove -Reason ... (owner) writes it.")
    reviewed = git("rev-parse", "--verify", "--quiet", f"{last.reviewed_sha}^{{commit}}",
                   cwd=cwd, check=False).strip()
    if not reviewed or subprocess.run(
            ["git", "merge-base", "--is-ancestor", reviewed, sha], cwd=cwd,
            check=False).returncode != 0:
        raise GateError(f"the commit reviewed in round {last.number} ({last.reviewed_sha}) is "
                        "not in the pushed history (rebased or amended?): review again.")
    # Commits after the review that are not main's own (a merge of main brings those in;
    # they were reviewed in their own PRs).
    unreviewed = [c for c in git("rev-list", sha, f"^{reviewed}", f"^{base}", cwd=cwd).split()
                  if changed_outside_reviews(c, cwd)]
    if unreviewed:
        what = "owner approval" if last.reviewer == OWNER else "review"
        lines = "\n    ".join(f'commit {c[:7]} ("{_subject(c, cwd)}") came after the last '
                              f"{what} (round {last.number}, at {last.reviewed_sha[:7]})"
                              for c in reversed(unreviewed))
        raise GateError(f"{len(unreviewed)} commit(s) after the last review change code:"
                        f"\n    {lines}\n  review them (scripts/review.ps1), or, once the AI "
                        "rounds are used up, the owner approves them "
                        "(scripts/review.ps1 -OwnerApprove -Reason ...).")
    if last.unparsed:
        raise GateError(f"round {last.number} in {path} has findings the gate cannot read "
                        "(each needs a [blocker|major|minor|nit] tag, or 'None.'):\n    "
                        + "\n    ".join(last.unparsed) + "\n  review again.")
    if last.blocking:
        raise GateError(f"round {last.number} has blocking findings — fix them and review "
                        "again:\n    " + "\n    ".join(last.blocking))
    return last


def _current_branch(cwd: Path | None) -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd).strip()


def _tree_is_clean(cwd: Path | None) -> bool:
    return not git("status", "--porcelain", "--", ".", ":(exclude)reviews", cwd=cwd).strip()


def run_review_script(cwd: Path | None) -> int:
    """Run scripts/review.ps1 -Gate; its own output explains success or failure."""
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if shell is None:
        print("review-gate: PowerShell not found, cannot run scripts/review.ps1.",
              file=sys.stderr)
        return 1
    root = Path(git("rev-parse", "--show-toplevel", cwd=cwd).strip())
    return subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(root / "scripts" / "review.ps1"), "-Gate"],
                          cwd=root, check=False).returncode


NEEDS_REVIEW = ("no independent review", "has no review round", "after the last review",
                "not an independent reviewer", "not in the pushed history",
                "findings the gate cannot read")


def gate(updates: Iterable[str], cwd: Path | None = None,
         run_review: Callable[[Path | None], int] | None = run_review_script) -> int:
    refused = False
    for line in updates:
        parts = line.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, remote_ref, _remote_sha = parts
        if remote_ref == PROTECTED:
            print("review-gate: pushing to main is blocked. Push a feat/fix branch and open a "
                  "PR (AGENTS.md).", file=sys.stderr)
            refused = True
            continue
        if local_sha == ZERO or not remote_ref.startswith("refs/heads/"):
            continue                              # branch deletion or tag
        branch = remote_ref.removeprefix("refs/heads/")
        try:
            check_branch(branch, local_sha, cwd)
            continue
        except GateError as e:
            reason = str(e)
        print(f"review-gate: push of {branch} refused: {reason}", file=sys.stderr)
        refused = True
        can_review = (run_review is not None and any(k in reason for k in NEEDS_REVIEW)
                      and _current_branch(cwd) == branch
                      and git("rev-parse", "HEAD", cwd=cwd).strip() == local_sha)
        if not can_review:
            print(f"review-gate: run  powershell -File scripts/review.ps1  on {branch}, commit "
                  f"{review_path(branch)}, then push again.", file=sys.stderr)
            continue
        if not _tree_is_clean(cwd):
            print("review-gate: commit or stash your changes first (the reviewer reads "
                  "committed history), then push again.", file=sys.stderr)
            continue
        print("review-gate: running the independent review now ...", file=sys.stderr)
        if run_review(cwd) != 0:
            print("review-gate: the review did not complete (see above), so the push is "
                  "blocked. Nothing was recorded.", file=sys.stderr)
        else:
            print(f"review-gate: a new round was written to {review_path(branch)}. Read it, "
                  "fix blocker/major findings, commit the file, then push again.",
                  file=sys.stderr)
    return 1 if refused else 0


def signer_name(last: Round) -> str:
    """The owner's name without the email (PR comments and CI logs are widely visible)."""
    return last.who.split(" <")[0].strip() or "the owner"


def owner_notice(branch: str, last: Round) -> str:
    """Markdown for the PR when an owner approval (not an AI review) covers the head."""
    return ("<!-- review-gate-owner -->\n"
            "### ⚠️ Owner approval — not an AI review\n\n"
            f"The last round ({last.number}) of `{review_path(branch)}` is an **owner "
            f"approval** by {signer_name(last)} for the commits up to "
            f"`{last.reviewed_sha}`. No independent model reviewed them.\n\n"
            f"**Reason:** {last.reason or '(none given)'}\n")


def ci(branch: str, sha: str) -> int:
    """CI mode (`review_gate.py --ci <branch> <sha>`): same check on the PR head, so a push
    that skipped the local hook still fails the PR. Never runs a reviewer. For an owner
    approval it writes the PR notice to $REVIEW_GATE_NOTICE (if set) and the job summary."""
    try:
        last = check_branch(branch, sha)
    except GateError as e:
        print(f"::error::review gate: {e}", file=sys.stderr)
        return 1
    if last is not None and last.reviewer == OWNER:
        notice = owner_notice(branch, last)
        reason = " ".join(last.reason.split())   # one line: a newline ends a workflow command
        print(f"::warning::review gate: {branch} at {sha[:12]} is covered by an OWNER "
              f"APPROVAL ({signer_name(last)}), not an AI review. Reason: {reason}")
        for var in ("REVIEW_GATE_NOTICE", "GITHUB_STEP_SUMMARY"):
            if os.environ.get(var):
                with open(os.environ[var], "a", encoding="utf-8") as f:
                    f.write(notice)
        return 0
    print(f"review gate: {branch} at {sha[:12]} is covered by an independent review.")
    return 0


def check_body(path: Path) -> int:
    """`review_gate.py --check-body <file>`: 0 if a reviewer's answer has findings the gate
    can read (used by review.ps1 to reject a malformed answer and try the next reviewer)."""
    _, unparsed = parse_findings(path.read_text(encoding="utf-8"))
    for item in unparsed:
        print(f"unreadable finding: {item}", file=sys.stderr)
    return 1 if unparsed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--ci"] and len(sys.argv) == 4:
        sys.exit(ci(sys.argv[2], sys.argv[3]))
    if sys.argv[1:2] == ["--check-body"] and len(sys.argv) == 3:
        sys.exit(check_body(Path(sys.argv[2])))
    auto = os.environ.get("REVIEW_GATE_AUTORUN", "1") != "0"
    sys.exit(gate(sys.stdin, run_review=run_review_script if auto else None))
