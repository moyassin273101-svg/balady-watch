# Review: feat/backend-review-gate

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: claude (claude/claude-sonnet-5-5); round 3: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 3 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - main...a348f22 on 2026-12-06 16:02._

### Verdict
approve with nits

### Findings
1. **[minor]** pyproject.toml:37 — rule 1.1: `scripts/review_gemini.py` imports `from google import genai`, but `google-genai` is not declared under `[project.optional-dependencies] dev`. A developer setting up the environment via `pip install -e ".[dev]"` will encounter a `ModuleNotFoundError` if the review chain reaches the Gemini fallback. Fix: add `google-genai` to the `dev` dependency list in `pyproject.toml`.
2. **[nit]** app/services/importer.py:114 — rule 2.1: `def cell(col: str, values: tuple = values) -> object:` redefines the helper function on every loop iteration. Fix: define `_get_cell(values: tuple, col: str) -> object` once outside the row loop.

### Notes
- The review gate (`scripts/review_gate.py`, `scripts/review.ps1`) and its fail-closed design (denying self-checks, verifying commit ancestry, refusing pushes on blocker/major findings) are thoroughly tested in `test_review_gate.py`.
- Switching `_other_active_global_admin_grants` to count grants rather than distinct users cleanly resolves the pre-0006 duplicate grant revocation issue without breaking the last-admin invariant.
- Per `AGENTS.md`, this branch touches admin grant revocation and will owe a Codex round after 2026-12-22.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - main...ce3d7fc on 2026-12-06 16:05._

### Verdict
`changes requested`

### Findings
1. **[major]** scripts/review.ps1:188 — rule 3.2 / AGENTS.md "nothing reads `.env` secrets": the `claude -p` reviewer is not read-only and can reach `.env`. `--disallowedTools` blocks only `Read(./.env*)`. `Grep` and `Glob` stay open. `Bash(git diff:*)` also allows `git diff --no-index /dev/null .env` (reads any file) and `git diff --output=<file>` (writes any file). The tree-clean check only sees non-ignored paths. A prompt injected through the reviewed diff could put secrets into the review body, which is committed and pushed. Fix: deny `Grep(.env*)`, `Glob(.env*)` and `Bash(git diff *--no-index*)`/`--output*`, or drop Bash and send the diff as text, as the Gemini path does. Add a `Read` deny for absolute paths. Re-word the AGENTS.md claim to match what is enforced.

2. **[major]** scripts/review_gate.py:37 (also `Get-ReviewBody` in scripts/review.ps1) — rule 1.1 / 3.4: the blocker check fails open. `FINDING_RE` matches only `1. **[major]**` (lowercase, numbered list). A reviewer writing `- **[Blocker]**`, `1) **[major]**` or `**[BLOCKER]**` passes the gate. The `### Verdict` line is never parsed, so `changes requested` with oddly formatted findings still passes. `Get-ReviewBody` only checks that the two headings exist. Fix: match `\[(blocker|major)\]` case-insensitively anywhere in the Findings section. Also block when the verdict is `changes requested`. Reject a round whose Findings section is neither `None.` nor parseable. Add tests for these cases.

3. **[minor]** scripts/review_gate.py:117 — rule 1.1: merging or rebasing onto a newer `main` forces a re-review. After a merge of `main`, `rev-list reviewed..sha` includes main's own non-merge commits, and these change code. They are reported as "unreviewed" and the push is refused. A rebase hits "not in the pushed history". Each re-review uses one of the 3 rounds, so the branch can reach the cap and need the owner. Merge commits with conflict-resolution edits are treated as review-only, because `diff-tree` prints nothing for a merge. Fix: use `rev-list --no-merges sha ^reviewed ^base`. Inspect merge commits with `-m`/`--cc`. Add a merge-from-main test.

4. **[minor]** .github/workflows/pr-agent.yml:10 — rule 3.4: the `issue_comment` trigger has no author check. The comment says fork PRs get no secrets, but comment events run with repo secrets for any commenter. Anyone who can comment can spend the Gemini quota with `/review` or `/ask`. Fix: also require `contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)` for comment events.

5. **[minor]** docs/DECISIONS.md (2026-12-06 review-gate row) — design/docs consistency: the row says "Gemini only sees PR diffs on GitHub, never runs locally". `scripts/review_gemini.py` runs locally from `review.ps1` and sends the diff plus AGENTS/CLAUDE/checklist to Gemini before any PR exists. The row also gives the backend fallback as `claude -p`, but the implemented chain is deepseek → mimo → Gemini → claude. Fix: align the row with the code. Say explicitly that local diffs go to Gemini, and revisit this before real customer data is in the repo.

6. **[minor]** pyproject.toml:37 — CI parity: dev deps use `ruff>=0.15`, but pre-commit pins `v0.17.6`. CI's `ruff check .` may use a different version from the hook, so results can differ despite the "same rules" comment. Fix: pin `ruff==0.17.6` (or bump the hook in step with it).

7. **[minor]** scripts/review_gemini.py, scripts/hooks/eslint_web.py — rule 8.1: new behavior without tests. `api_key()` .env parsing, the exit-code mapping (3 = limit, 4 = no key) and the eslint path handling have no unit tests. Fix: add network-free tests that monkeypatch `genai`, and a test for `main()` in eslint_web.

8. **[nit]** CLAUDE.md:53-54 — the layout still says "rules Codex reviews every PR against" and "Codex review output per branch". Fix: say "independent reviewers".

9. **[nit]** AGENTS.md:11 — rule 2.4: the ownership table does not list `.gitleaks.toml` or `pyproject.toml`. This diff edits both. Fix: add them to Claude's owned files.

10. **[nit]** tests/test_users_access.py (new test) — `Role` and `UserRole` are already imported at module level, so the in-function `from app.models import Role, UserRole` is redundant. `from sqlalchemy import text` can go to the top.

11. **[nit]** pyproject.toml `[tool.ruff]` — ruff treats the root `alembic/` directory as first-party. That is why `from alembic import command` now sorts differently from `from alembic.config import Config` in app/migrations.py. Fix: set `known-third-party = ["alembic"]` and drop the import churn in alembic/versions/*.py.

### Notes
- The `_other_active_global_admin_grants` change in app/services/users.py and its test are correct. Counting grants lets an admin drop a duplicate copy. The last-admin guard still holds, and the first and second revokes are both tested. This touches Casbin and role grants, so it stays on the Codex-owed list after 2026-12-22.
- The gate runs only locally. A hand-written `reviews/*.md` passes it, and `--no-verify` skips it. AGENTS.md says every commit that reaches GitHub is independently reviewed, which a hook alone cannot guarantee. Consider a CI job that runs `review_gate.check_branch` on the PR head.
- `REVIEW_AUTHOR_MODEL_BACKEND` is a static guess (`claude-opus-5-5`), and the `claude -p` fallback defaults to `claude-sonnet-5-5`. If the authoring session runs on that model, the "never the author's model" rule is not met. Nothing detects the real author model.
- Several `review.ps1` details are small. `$spec` and `$model` from `.env` go unquoted into the `cmd /c` line. The `\b401\b|\b429\b` log watch can false-trigger and abort the chain as "login". `git rev-parse --short` can be ambiguous at 7 characters. The gate uses `origin/main` while the review diff uses local `main`.
- The edits to alembic/versions/0001–0006 are import ordering only, with no revision or DDL change. That is acceptable, but those files are normally frozen once applied.

## Round 3

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...2efa973e65b0 on 2026-12-06 16:28._

### Verdict
`approve`

### Findings
None.

### Notes
* The review gate and multi-model fallback chain (`opencode` -> `gemini` -> `claude`) are thoroughly designed, failing closed when reviews are missing, stale, or have unparsed findings.
* The change to `_other_active_global_admin_grants` in `app/services/users.py` cleanly addresses duplicate admin grant revocations without breaking the last-admin invariant, and is properly documented as owing a post-2026-12-22 Codex review in `AGENTS.md`.
* Hermetic test coverage added for `review_gate`, `review_gemini`, and `eslint_web` runs without network access and exercises failure modes effectively.
