# Review: feat/backend-owner-round

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
