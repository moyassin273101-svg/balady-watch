# Review: feat/backend-owner-round

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'); opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a54a8ba18c62 on 2026-12-07 09:43._

### Verdict
`approve with nits`

### Findings

1. **[minor]** `scripts/review_gate.py:116-121,161` — rule 3.4 / AGENTS.md "Review gate": the gate accepts a round whose reviewer token is `owner` with no signer at all. `REVIEWER_RE` only needs `_Reviewer: owner ... - <base>...<sha> on `, so a hand-written line without the `(Name <email>; ...)` parentheses passes, even though `AGENTS.md:80-81` and `docs/DECISIONS.md` say the round is "signed with the owner's git `user.name`/`user.email`", and the comment claims "by the owner". Fix: for `OWNER` rounds require a non-empty `who` (and probably a non-empty `reason`) and refuse with a clear message otherwise.

2. **[minor]** `.github/workflows/ci.yml:57-79` — rule 1.2: the purely informational "Label an owner approval" step runs under `bash -eo pipefail`, so any `gh`/API failure (transient error, a marker comment someone deleted, or a read-only `GITHUB_TOKEN` on a fork PR) fails the required review-gate job even though the gate itself passed. A cosmetic comment should not block the PR. Fix: `continue-on-error: true` on that step (or guard the `gh` calls with `|| true` and a warning).

3. **[minor]** `scripts/review.ps1:171-177` — rule 1.2: `-OwnerApprove` clears a previous round's `blocker`/`major` findings (the owner round's own `### Findings` is `None.`) without showing the owner what is being overridden; the script prints only the commits. Fix: before the confirmation prompt, print the last round's `[blocker]`/`[major]` items (and how many AI rounds were used) so the approval is informed.

4. **[minor]** `AGENTS.md:46-50` — rule docs consistency: the pre-push bullet still says the last round must be "by an independent reviewer (opencode, gemini, claude, codex; never an author 'self-check')", contradicting the new owner-approval bullet at lines 78-85 and the implemented gate (`ACCEPTED = INDEPENDENT + owner`). Fix: add "or an owner approval" to that bullet (and soften the "reviewed by a model" headline at line 41).

5. **[nit]** `scripts/review_gate.py:266-273` — `owner_notice` splices `last.who`, which already ends in "; owner approval, not an AI review", into the sentence, producing "is an **owner approval** by Name <email>; owner approval, not an AI review for the commits up to …", and it publishes the owner's email in a PR comment. Fix: store only the signer in `who` (or cut at the first `; `) and let the heading carry the "not an AI review" wording.

6. **[nit]** `scripts/review.ps1:109-117,144` — the `-OwnerApprove` block is placed after the reviewer-chain setup and the `^[A-Za-z0-9._:/-]+$` model-id check, so a malformed `REVIEW_*` value in `.env` aborts an owner approval even though no reviewer will run. Fix: handle `-OwnerApprove` before the chain is built.

7. **[nit]** `scripts/review.ps1:163-168` — `$prev` uses `^_Reviewer: \S+.*? - …` and does not tolerate a reviewer line split by a stray CR (the gate's `REVIEWER_RE` does), so on such an older file `$from` falls back to `$Base` and the approval lists every commit since main as "approved". Fix: reuse the gate's tolerant pattern, or skip the fallback commits that predate the last round.

### Notes
- The gate now accepts an `owner` round based on file text alone; anyone who can commit `reviews/<branch>.md` (including an agent, despite `AGENTS.md:84-85`) can produce one that also clears the 3-AI-round cap and earlier `blocker`/`major` findings. This matches the "not a security boundary" wording in `docs/DECISIONS.md`, but a cheap extra control (e.g. requiring a GitHub approval/reaction from the owner's account in CI) would make the label in the PR comment actually meaningful.
- Renaming the `review-gate` job (`ci.yml:37`) changes the status-check name; if branch protection ever requires the old name, the PR will never go green — check the repository settings.
- The approval lists `$from..HEAD` limited to non-`reviews/` paths, so a merge of `main` after the last round shows main's commits as "approved"; harmless for the gate (it excludes `base`) but noisy in the signed record.
- Test coverage: the round-limit arithmetic (`$total - $codexRounds - $ownerRounds`), the interactive refusals and the gate-mode refusal are untested (PowerShell is not exercised in CI); `test_owner_round_format_matches_the_gate_tests` only asserts substrings of `review.ps1`.
- Commit `72a5b96` uses `ci:`, which is not one of the prefixes enumerated in `CLAUDE.md:144` / checklist 7.5 (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`).

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...7c6f902ae93e on 2026-12-07 10:16._

### Verdict
approve with nits

### Findings

1. **[minor]** `.github/workflows/ci.yml:40-47` — rule 3 (security / least privilege): the job now grants `pull-requests: write`, while `actions/checkout` keeps the token in `.git/config` (its `persist-credentials` default is `true`) and the very next step runs the PR's own `scripts/review_gate.py`. That PR-controlled code can read the token from the checkout credentials and edit PR comments/labels/body with it. On fork PRs the token is read-only, so the exposure is same-repo PRs, but the gate exists precisely because a branch author is not fully trusted. Fix: add `persist-credentials: false` to the checkout step (the gate only reads local history and never pushes) and keep the token only in the fixed-shell "Label" step; alternatively split that step into its own job that does not execute PR code.

2. **[minor]** `CLAUDE.md:106-108` (also `.githooks/pre-push:4`) — docs consistency: both still say the pre-push hook refuses any commit "not covered by an independent round", omitting the new owner-approval path that `AGENTS.md:46-50` and `docs/DECISIONS.md` now document. A reader who follows `CLAUDE.md` will not know an owner round is accepted. Fix: add "or a signed owner approval" to the hook description and the `CLAUDE.md` workflow bullet, as was done in `AGENTS.md`.

3. **[nit]** `scripts/review_gate.py:292-293` — rule 3.2: the `::warning::` line interpolates `last.who`, which includes the owner's email, while `owner_notice()` deliberately drops it (and the test asserts the email is absent from the notice). The address is already committed in `reviews/`, so this is not a new leak, but the two outputs should not disagree. Fix: use `last.who.split(' <')[0]` in the warning too (and flatten newlines so a hand-written multi-line reason cannot split the workflow command).

4. **[nit]** `scripts/review.ps1:147` — rule 1.1: `$signer` strips `(` and `)` but not `;`, which is the delimiter the gate's `detail` regex (`scripts/review_gate.py:117`) and the reviewer line use. A git `user.name` containing `;` produces a round the script says it saved but the gate then refuses as "an owner approval without a signer". Fix: also replace `;` (and collapse whitespace) in `$signer`, and add a test if you change the sanitization.

5. **[nit]** `AGENTS.md:35-36` (commit `72a5b96`) — rule 7.5: the commit uses `ci:`, which is not one of the prefixes enumerated here and in `CLAUDE.md:144` (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`). Fix: use `chore:` (or add `ci:` to the allowed list in both files).

### Notes
- The gate accepts an owner round from committed text alone: anyone who can commit `reviews/<branch>.md` can write `_Reviewer: owner (Name <email>; …)` plus a `### Reason` and clear the gate, the 3-round cap and earlier `blocker`/`major` findings. This matches the "not a security boundary" wording in `docs/DECISIONS.md`, but the CI comment/label is therefore advisory, not proof the owner acted.
- Renaming the `review-gate` job (`ci.yml:37`) changes the status-check name; if branch protection requires the old name, PRs will never go green — check the repository settings before merging.
- The PowerShell owner path (round-limit arithmetic, the interactive/agent refusals, the `$from`/`$commits` selection) has no unit test; only the Python gate side is covered. `test_owner_round_format_matches_the_gate_tests` only checks substrings, so `owner_text()` and `review.ps1` can still drift.
- The new `test_powershell_scripts_are_ascii_only` reads raw bytes, so a UTF-8 BOM in any `scripts/*.ps1` fails it even though PowerShell 5.1 would accept it — worth confirming all three scripts are BOM-less.
- `parse_rounds` takes `who` from the first `(` on the reviewer line, so a signer name containing `;` is truncated (finding 4), and both the PR comment and the `::warning::` embed `last.reason` verbatim; a hand-written multi-line reason would split the workflow command.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings'), opencode/mimo-v2.6-flash-free: answer is not a readable review (needs '### Verdict' and tagged '### Findings')) - origin/main...81389f8bbd24 on 2026-12-07 10:34._

### Verdict
approve

### Findings
None.

### Notes
- Clean design: owner approvals provide an audited escape hatch without bypassing git hooks or resorting to `--no-verify`.
- Privacy in CI is properly handled by displaying the signer's name while omitting their email address from PR comments and workflow warning logs.
- The ASCII-only regression test for PowerShell scripts prevents silent UTF-8 encoding traps on Windows PowerShell 5.1.
