# Review: fix/backend-review-gate-crlf

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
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
