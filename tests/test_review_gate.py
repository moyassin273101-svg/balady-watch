"""Pre-push review gate (scripts/review_gate.py) on a throwaway local git repo (no network)."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_gate  # noqa: E402

BRANCH = "feat/backend-x"
REVIEW = "reviews/feat-backend-x.md"
ZERO = "0" * 40


def run(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def commit(repo: Path, path: str, text: str, msg: str) -> str:
    f = repo / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    run(repo, "add", path)
    run(repo, "commit", "-q", "-m", msg)
    return run(repo, "rev-parse", "HEAD")


def review_text(sha: str, reviewer: str = "opencode (opencode/deepseek-v4.1-flash-free)",
                findings: str = "None.") -> str:
    return (f"# Review: {BRANCH}\n\n## Round 1\n\n_Reviewer: {reviewer} - main...{sha[:7]} "
            f"on 2026-12-06 10:00._\n\n### Verdict\n`approve`\n\n### Findings\n{findings}\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    run(tmp_path, "init", "-q", "-b", "main")
    run(tmp_path, "config", "user.email", "t@example.test")
    run(tmp_path, "config", "user.name", "t")
    run(tmp_path, "config", "commit.gpgsign", "false")
    commit(tmp_path, "app.py", "x = 1\n", "init")
    run(tmp_path, "checkout", "-q", "-b", BRANCH)
    return tmp_path


def push(repo: Path, sha: str, ref: str = f"refs/heads/{BRANCH}") -> int:
    return review_gate.gate([f"refs/heads/{BRANCH} {sha} {ref} {ZERO}\n"], cwd=repo,
                            run_review=None)


def test_push_to_main_is_refused(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sha = run(repo, "rev-parse", "HEAD")
    assert push(repo, sha, "refs/heads/main") == 1
    assert "pushing to main is blocked" in capsys.readouterr().err


def test_code_commit_without_review_file_is_refused(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sha = commit(repo, "app.py", "x = 2\n", "change")
    assert push(repo, sha) == 1
    assert "no independent review" in capsys.readouterr().err


@pytest.mark.parametrize("reviewer", ["opencode (opencode/deepseek-v4.1-flash-free)",
                                      "gemini (gemini/gemini-3.8-flash)",
                                      "claude (claude/claude-sonnet-5-5)", "codex (codex)"])
def test_reviewed_branch_with_only_the_review_commit_after_it_passes(repo: Path,
                                                                     reviewer: str) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, review_text(code, reviewer=reviewer), "review")
    assert push(repo, sha) == 0


def test_code_commit_after_the_review_is_refused(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    commit(repo, REVIEW, review_text(code), "review")
    sha = commit(repo, "app.py", "x = 3\n", "unreviewed change")
    assert push(repo, sha) == 1
    assert "after the last review change code" in capsys.readouterr().err


def test_self_check_is_not_an_independent_review(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, review_text(code, reviewer="author self-check"), "review")
    assert push(repo, sha) == 1
    assert "not an independent reviewer" in capsys.readouterr().err


@pytest.mark.parametrize("severity, allowed", [("major", False), ("blocker", False),
                                               ("minor", True), ("nit", True)])
def test_only_blocker_and_major_findings_block(repo: Path, severity: str,
                                               allowed: bool) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    finding = f"1. **[{severity}]** app.py:1 — rule 1.1: wrong. Fix: right."
    sha = commit(repo, REVIEW, review_text(code, findings=finding), "review")
    assert push(repo, sha) == (0 if allowed else 1)


def test_reviewed_commit_missing_from_history_is_refused(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, review_text("deadbee" + "0" * 33), "review")
    assert push(repo, sha) == 1
    assert "not in the pushed history" in capsys.readouterr().err


def test_branch_deletion_and_tags_pass(repo: Path) -> None:
    assert review_gate.gate([f"(delete) {ZERO} refs/heads/{BRANCH} {ZERO}\n",
                             f"refs/tags/v1 {'1' * 40} refs/tags/v1 {ZERO}\n"],
                            cwd=repo, run_review=None) == 0


def test_stale_review_runs_the_reviewer_and_still_refuses(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The gate runs the review itself; the push waits until the new round is committed,
    and a failing reviewer blocks the push with the reason."""
    sha = commit(repo, "app.py", "x = 2\n", "change")
    calls: list[Path | None] = []

    def failing_review(cwd: Path | None) -> int:
        calls.append(cwd)
        return 1

    line = f"refs/heads/{BRANCH} {sha} refs/heads/{BRANCH} {ZERO}\n"
    assert review_gate.gate([line], cwd=repo, run_review=failing_review) == 1
    assert calls == [repo]
    assert "review did not complete" in capsys.readouterr().err
    assert review_gate.gate([line], cwd=repo, run_review=lambda cwd: 0) == 1
    assert "a new round was written" in capsys.readouterr().err


def test_parse_rounds_reads_reviewer_sha_and_blocking_findings() -> None:
    text = ("## Round 1\n\n_Reviewer: claude (fallback: Codex usage limit) - main...523a706 on "
            "2026-12-06 09:34._\n\n### Findings\n1. **[major]** a.py:1 — bad.\n"
            "2. **[nit]** b.py:2 — meh.\n\n## Round 2\n\n_Reviewer: gemini (gemini/gemini-3.8-"
            "flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached) - "
            "main...abcdef1 on 2026-12-06 11:00._\n\n### Findings\nNone.\n")
    r1, r2 = review_gate.parse_rounds(text)
    assert (r1.reviewer, r1.reviewed_sha, r1.blocking) == ("claude", "523a706",
                                                           ["**[major]** a.py:1 — bad."])
    assert (r2.reviewer, r2.reviewed_sha, r2.blocking, r2.unparsed) == (
        "gemini", "abcdef1", [], [])


@pytest.mark.parametrize("item", ["- **[Blocker]** a.py:1 — x", "1) **[major]** a.py:1 — x",
                                  "* **[MAJOR]** a.py:1 — x", "2. [ major ] a.py:1 — x"])
def test_blocking_tags_are_found_in_any_list_style_or_case(item: str) -> None:
    blocking, unparsed = review_gate.parse_findings(f"### Findings\n{item}\n")
    assert len(blocking) == 1 and unparsed == []


@pytest.mark.parametrize("findings", ["", "Looks bad, please fix the SQL.",
                                      "1. a.py:1 — no severity here"])
def test_unreadable_findings_fail_closed(findings: str) -> None:
    _, unparsed = review_gate.parse_findings(f"### Findings\n{findings}\n\n### Notes\n- x\n")
    assert unparsed


def test_missing_findings_section_fails_closed() -> None:
    assert review_gate.parse_findings("### Verdict\n`approve`\n")[1]


@pytest.mark.parametrize("none", ["None.", "None", "*None.*"])
def test_none_means_no_findings(none: str) -> None:
    assert review_gate.parse_findings(f"### Findings\n{none}\n") == ([], [])


def test_unreadable_last_round_refuses_the_push(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, review_text(code, findings="Please fix the SQL."), "review")
    assert push(repo, sha) == 1
    assert "cannot read" in capsys.readouterr().err


def test_merging_main_after_the_review_needs_no_new_review(repo: Path) -> None:
    """main's own commits were reviewed in their PRs; a clean merge adds nothing new."""
    code = commit(repo, "app.py", "x = 2\n", "change")
    commit(repo, REVIEW, review_text(code), "review")
    run(repo, "checkout", "-q", "main")
    commit(repo, "other.py", "y = 1\n", "someone else's merged PR")
    run(repo, "checkout", "-q", BRANCH)
    run(repo, "merge", "-q", "--no-edit", "main")
    assert push(repo, run(repo, "rev-parse", "HEAD")) == 0


def test_conflict_resolution_in_a_merge_needs_a_review(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    commit(repo, REVIEW, review_text(code), "review")
    run(repo, "checkout", "-q", "main")
    commit(repo, "app.py", "x = 9\n", "conflicting change on main")
    run(repo, "checkout", "-q", BRANCH)
    subprocess.run(["git", "merge", "-q", "main"], cwd=repo, capture_output=True, check=False)
    (repo / "app.py").write_text("x = 3\n", encoding="utf-8")       # a new, unreviewed edit
    run(repo, "add", "app.py")
    run(repo, "commit", "-q", "--no-edit")
    assert push(repo, run(repo, "rev-parse", "HEAD")) == 1
    assert "after the last review change code" in capsys.readouterr().err


def test_reviewer_line_with_a_stray_cr_still_reads_as_independent(repo: Path) -> None:
    """Regression: a fallback reason with a CR (Python stderr on Windows) split the reviewer
    line once git normalised newlines; the gate read reviewer "?" and re-ran the review."""
    code = commit(repo, "app.py", "x = 2\n", "change")
    reviewer = ("claude (claude/claude-sonnet-5-5; after gemini/gemini-3.8-flash: 503 "
                "{'error':\r{'code': 503}})")
    path = repo / REVIEW
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:     # keep the raw CR
        f.write(review_text(code, reviewer=reviewer))
    run(repo, "add", REVIEW)
    run(repo, "commit", "-q", "-m", "review")
    assert push(repo, run(repo, "rev-parse", "HEAD")) == 0
    rounds = review_gate.parse_rounds(review_text(code, reviewer=reviewer).replace("\r", "\n"))
    assert (rounds[0].reviewer, rounds[0].reviewed_sha) == ("claude", code[:7])


def test_a_damaged_reviewer_line_does_not_borrow_an_anchor_from_the_findings() -> None:
    text = ("## Round 1\n\n_Reviewer: claude (no anchor here)._\n\n### Verdict\n`approve`\n\n"
            "### Findings\n1. **[nit]** x — see _ - main...abcdef1 on 2026 _\n")
    assert review_gate.parse_rounds(text)[0].reviewer == "?"


def test_ci_mode_checks_the_pr_head(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    monkeypatch.chdir(repo)
    assert review_gate.ci(BRANCH, code) == 1                # no review file
    sha = commit(repo, REVIEW, review_text(code), "review")
    assert review_gate.ci(BRANCH, sha) == 0


# --- Owner approval (scripts/review.ps1 -OwnerApprove) ---------------------------------


def owner_text(sha: str, reason: str = "tests only, no production code") -> str:
    """The round review.ps1 -OwnerApprove writes (kept in step with the script)."""
    return (f"# Review: {BRANCH}\n\n## Round 1\n\n_Reviewer: owner (Owner Name "
            f"<owner@example.test>; owner approval, not an AI review) - main...{sha[:12]} "
            f"on 2026-12-07 10:00._\n\n### Verdict\nowner approval\n\n### Reason\n{reason}\n\n"
            f"### Approved commits\n- {sha[:7]} change\n\n### Findings\nNone.\n")


def test_owner_approval_is_accepted_and_parsed(repo: Path) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, owner_text(code), "owner approval")
    assert push(repo, sha) == 0
    [r] = review_gate.parse_rounds(owner_text(code))
    assert (r.reviewer, r.who, r.reason) == ("owner", "Owner Name <owner@example.test>",
                                             "tests only, no production code")
    assert r.blocking == [] and r.unparsed == []


def test_code_after_owner_approval_is_refused_naming_the_commit(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    commit(repo, REVIEW, owner_text(code), "owner approval")
    late = commit(repo, "app.py", "x = 3\n", "sneaky change")
    assert push(repo, late) == 1
    err = capsys.readouterr().err
    assert f'commit {late[:7]} ("sneaky change") came after the last owner approval' in err
    assert "-OwnerApprove" in err


def test_refusal_names_each_commit_after_the_review_oldest_first(
        repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    commit(repo, REVIEW, review_text(code), "review")
    first = commit(repo, "app.py", "x = 3\n", "first late")
    second = commit(repo, "app.py", "x = 4\n", "second late")
    assert push(repo, second) == 1
    err = capsys.readouterr().err
    assert err.index(first[:7]) < err.index(second[:7])
    assert f"came after the last review (round 1, at {code[:7]})" in err


def test_ci_labels_an_owner_approval_on_the_pr(repo: Path, monkeypatch: pytest.MonkeyPatch,
                                               tmp_path_factory: pytest.TempPathFactory,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, owner_text(code), "owner approval")
    notice = tmp_path_factory.mktemp("ci") / "notice.md"
    monkeypatch.chdir(repo)
    monkeypatch.setenv("REVIEW_GATE_NOTICE", str(notice))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert review_gate.ci(BRANCH, sha) == 0
    out = capsys.readouterr().out
    assert "OWNER APPROVAL (Owner Name)" in out and "owner@example.test" not in out
    body = notice.read_text(encoding="utf-8")
    assert "<!-- review-gate-owner -->" in body and "not an AI review" in body
    assert "tests only, no production code" in body and code[:12] in body
    assert "by Owner Name for" in body and "owner@example.test" not in body


def test_ci_writes_no_notice_for_an_ai_review(repo: Path, monkeypatch: pytest.MonkeyPatch,
                                              tmp_path_factory: pytest.TempPathFactory) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    sha = commit(repo, REVIEW, review_text(code), "review")
    notice = tmp_path_factory.mktemp("ci") / "notice.md"
    monkeypatch.chdir(repo)
    monkeypatch.setenv("REVIEW_GATE_NOTICE", str(notice))
    assert review_gate.ci(BRANCH, sha) == 0
    assert not notice.exists()


@pytest.mark.parametrize("signer", ["", " (someone; owner approval, not an AI review)"])
def test_owner_round_without_a_signer_is_refused(
        repo: Path, signer: str, capsys: pytest.CaptureFixture[str]) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    text = owner_text(code).replace(
        " (Owner Name <owner@example.test>; owner approval, not an AI review)", signer)
    sha = commit(repo, REVIEW, text, "hand-written owner round")
    assert push(repo, sha) == 1
    assert "without a signer" in capsys.readouterr().err


def test_owner_round_without_a_reason_is_refused(repo: Path) -> None:
    code = commit(repo, "app.py", "x = 2\n", "change")
    text = owner_text(code).replace("### Reason\ntests only, no production code\n\n", "")
    sha = commit(repo, REVIEW, text, "no reason")
    assert push(repo, sha) == 1
