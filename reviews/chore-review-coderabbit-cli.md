# Review: chore/review-coderabbit-cli

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...2d889d237354 on 2026-12-22 12:21._

### Verdict
changes requested

### Findings
1. **[major]** scripts/review_coderabbit.py:210 — rule coderabbit: **Reject failed completion results before writing approval.** The CLI can emit `status: "review_completed"` with `outcome: "failed"` or a positive `unreviewedFileCount`. Failed reviews also use a nonzero exit code. This code ignores all three signals. ([docs.coderabbit.ai](https://docs.coderabbit.ai/cli/agent-mode)) Without explicit skipped paths, such a result can reach `return OK` and produce `approve`. PowerShell then records the incomplete review as successful. Check `res.returncode` and the completion outcome before accepting the round. Keep successful reviews with findings eligible for normal severity handling.
2. **[minor]** scripts/review_coderabbit.py:142 — rule coderabbit: **Read Git filenames without quoting.** Git quotes unusual filenames unless `-z` is used. A changed `app/é.py` can therefore differ from the literal path in `reviewedFiles`. The comparison then reports a reviewed file as missing and rejects the CodeRabbit round. ([git-scm.com](https://git-scm.com/docs/git-diff)) Use `git diff --name-only -z` and split on `\0`. This also preserves ordinary filenames and filenames containing newlines.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...b8d6f6aacbb5 on 2026-12-22 12:33._

### Verdict
changes requested

### Findings
1. **[major]** scripts/review_coderabbit.py:116 — rule coderabbit: **Promote security findings that do not contain these two words.** A valid `minor` finding can have the comment `SQL injection: user input is concatenated into the query` and no category. The documented finding format does not require a security-category field. ([docs.coderabbit.ai](https://docs.coderabbit.ai/cli/agent-mode)) This comment matches neither `security` nor `vulnerab`. The adapter therefore emits `[minor]` and `approve with nits`. The gate accepts that finding as nonblocking, contrary to the security-promotion rule in `docs/REVIEW_GATE.md:103-111`. Use reliable security classification where available. Cover security findings named SQL injection, XSS or CSRF without requiring the word `security`. Add a regression case without either matched word.
2. **[minor]** scripts/review_coderabbit.py:214 — rule coderabbit: **Accept `completed_with_warnings` reviews that have no unreviewed files.** The agent-mode contract says `completed_with_warnings` with no files left to review does not by itself indicate failure. This check rejects every outcome except `completed`, so such a review is reported as failed before the coverage checks run. Accept that outcome here. Keep the exit-code check and the unreviewed-file check.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...ad27b3592cf9 on 2026-12-22 12:47._

### Verdict
approve with nits

### Findings
1. **[minor]** scripts/review_coderabbit.py:137 — rule coderabbit: **Old CLI findings can reach this parser with empty text.** CLI versions before 0.9.0 include `comment` only when `codegenInstructions` is empty. This adapter reads `comment` and `title`. Pre-0.9.0 output also lacks `title`, so a finding that has only `codegenInstructions` produces an empty description. Fall back to `codegenInstructions` so the fix instructions stay visible. <details> <summary>Step by step</summary> 1. The version check accepts any installed CLI that exits with code 0 for `--version`. It sets no minimum version. (scripts/review_coderabbit.py:259-265) 2. An older CLI emits a finding with `codegenInstructions` set and no `comment`. (https://docs.coderabbit.ai/cli/agent-mode, "Review output") 3. **The adapter drops `codegenInstructions`.** Its fallback chain stops at `title`, which pre-0.9.0 output also lacks. (scripts/review_coderabbit.py:137-138) **Expected** — The finding text reaches the description. **From code** — `text` is empty, so the description is `""`. </details>
2. **[minor]** scripts/review_coderabbit.py:149 — rule coderabbit: **Literal backslashes in Git paths make a reviewed file count as unreviewed.** `file_list` converts `\` to `/` in `reviewedFiles` entries, but `diff_files` returns the raw Git paths. On POSIX, a file named `app/a\b.py` is reported as `app/a/b.py` in the reviewed set. The diff still contains `app/a\b.py`, so the coverage check treats the file as unreviewed. The script then returns the incomplete result (exit 7), and the wrapper never accepts that result as a pass. Normalize the diff side the same way. Do not remove the conversion on line 149. Windows CLI output can use backslash separators, and removing the conversion would make those entries fail to match the forward-slash paths from Git. <details> <summary>Step by step</summary> 1. The CLI reports `app/a\b.py` in `reviewedFiles`. This is a valid POSIX filename. (scripts/review_coderabbit.py:149) 2. `file_list` converts it to `app/a/b.py`. (scripts/review_coderabbit.py:149) 3. `diff_files` returns `app/a\b.py` from `git diff -z`, with no conversion. (scripts/review_coderabbit.py:153-159) 4. **`unreviewed` checks `f not in seen` with the raw diff path, so `app/a\b.py` is not in the set.** (scripts/review_coderabbit.py:166-169) 5. Th

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
