# Review: fix/backend-review-gate-crlf

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...2a81dd6b48ac on 2026-12-06 17:56._

### Verdict
approve with nits

### Findings

1. **[minor]** scripts/review_gate.py:38 — rule 1.1: the new `(?ms)…^_Reviewer: (\S+).*? - \S+?\.\.\.([0-9a-f]{7,40}) on ` lets the non-greedy `.*?` cross newlines across the *entire round body*, not just the reviewer line. That fixes the split-CR case, but it also means that if a round's `_Reviewer:` line is missing or malformed (e.g. an old/hand-edited file), the parser can still find a ` - <base>...<sha> on ` anchor later in the Findings/Notes and accept that as the reviewed commit, weakening the gate's fail-closed behaviour (it would otherwise fall back to reviewer `"?"`). Fix: bound the cross-line part to the reviewer line only — allow at most one line break (e.g. `[^\n]*(?:\n[^\n]*)?` before ` - \S+?\.\.\.`) instead of an unbounded `.*?` over the whole round, or stop the search at the first blank line.

2. **[nit]** scripts/review.ps1:158 (commit `2a81dd6`) — rule 7.5: the commit bundles two independent fixes ("keep failure reasons on one line" and "survive a failing taskkill") in a single commit. Fix: split into two commits, one per fix, so each is reviewable/revertible on its own.

### Notes
- The regression test is well targeted; it relies on `subprocess` universal-newline translation in `git show` to reproduce the split. That is correct today, but consider also asserting `rounds[0].reviewed_sha` in the split case so the anchor parsing (not just the reviewer name) is locked.
- `Stop-Tree`'s `cmd /c "taskkill … >NUL 2>&1"` correctly avoids the PS 5.1 `NativeCommandError`-on-stderr problem, but its non-zero exit code is ignored. If `$PSNativeCommandUseErrorActionPreference = $true` (PS 7.3+) were ever set, a failing `taskkill` would throw under `$ErrorActionPreference = "Stop"`. Not set by the script, so fine — just noting it.
- `One-Line` and `Stop-Tree` have no automated tests (no PowerShell test harness); the reader side is covered by the new gate test, which is the more important half.
- The `-replace " - ", " / "` on `$why` also rewrites any ` - ` inside attempt details; harmless, but slightly surprising if a reviewer detail legitimately contains " - ".
- `One-Line`'s 300-char cap now applies to the whole `detail` (prefix + tail) rather than the tail alone; the resulting message is shorter than before, which is acceptable.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...d7a1508e01ec on 2026-12-06 18:06._

### Verdict
approve with nits

### Findings
1. **[nit]** scripts/review_gate.py:39-40 — rule 1.1: the blank-line guard (`\n(?!\s*\n)`) still lets a malformed `_Reviewer:` line cross other non-blank lines (it will consume `### Verdict`/`### Findings` if the separating blank line is ever absent) and take an anchor from them. The writer always inserts that blank line (`review.ps1:295` emits `stamp._\n\n$body`), so a normal file cannot reach this; it is only reachable in a hand-edited/damaged file, which the gate already says it cannot fully defend against. Fix: also stop at the next Markdown heading (e.g. add `|(?=\n#)` to the guard), or leave it and document that the format guarantees the blank line. This is the residual of round 1 finding 1; the blank-line stop does address the normal case.

2. **[nit]** scripts/review.ps1:158-171 (commit `2a81dd6`) — rule 7.5 (one logical change per commit): the round-1 fix still puts two independent fixes in one commit: "keep failure reasons on one line" (`One-Line`) and "survive a failing taskkill" (`Stop-Tree`). Fix: split into two commits since the branch is not yet pushed, or record it as an accepted nit.

### Notes
- Round 1 finding 1 is addressed for the normal case, and the two new tests cover both sides: `test_reviewer_line_with_a_stray_cr_still_reads_as_independent` also asserts `reviewed_sha` (round 1's note), and `test_a_damaged_reviewer_line_does_not_borrow_an_anchor_from_the_findings` locks the blank-line stop.
- `One-Line` truncates by UTF-16 code units, so a log tail with an emoji straddling the 300th unit becomes U+FFFD, and it does not normalize U+2028/U+2029. Harmless for the reviewer line, just cosmetic.
- `$why`'s `" - "` → `" / "` also rewrites a legitimate ` - ` inside a fallback detail; harmless but slightly surprising in the header line.
- `One-Line`/`Stop-Tree` still have no automated tests (no PowerShell harness); the gate-side reader is covered, which is the important half.
- `Stop-Tree`'s non-zero `taskkill` exit is ignored; under `pwsh` 7.3+ with `$PSNativeCommandUseErrorActionPreference = $true` it could still raise under `-ErrorAction Stop`, but `run_review_script`/the docs use `powershell` 5.1, where this switch does not exist.
