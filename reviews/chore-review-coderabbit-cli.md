# Review: chore/review-coderabbit-cli

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli)  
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
