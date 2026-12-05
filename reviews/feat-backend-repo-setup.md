# Review: feat/backend-repo-setup

**Reviewed by:** claude  
**Checklist:** docs/REVIEW_CHECKLIST.md

> **Codex review pending.** Reviewed by claude only. Re-run with `-Reviewer codex` once the Codex limit resets; mandatory if this PR touches auth, permissions or tokens (AGENTS.md).

## Round 1

_Reviewer: claude (fallback: Codex usage limit) - main...075b7db on 2026-12-05 18:08._

### Verdict
`approve with nits`

### Findings
1. **[minor]** .github/workflows/ci.yml:31 — rule 6.1: the drift check compares `openapi.json` byte for byte with what `app.openapi()` outputs. That output depends on the installed FastAPI and Pydantic versions, and `pyproject.toml` only has a lower bound (`fastapi>=0.110`, Pydantic not pinned at all). A new FastAPI or Pydantic release can make CI fail, and `tests/test_openapi_export.py:42` fail locally, with no API change. Developers on different versions will also keep overwriting each other's `openapi.json`. Fix: pin FastAPI and Pydantic to a compatible range (e.g. `fastapi>=0.110,<0.116`), or add a constraints/lock file used by both CI and local setup, and note in CLAUDE.md that `export-openapi` must run on the pinned versions.
2. **[nit]** scripts/review.ps1:97 and :109 — rule 2.4 / AGENTS.md "Review process" step 3: the 3-round cap is counted per reviewer, so one branch can collect up to 6 rounds (3 claude + 3 codex). AGENTS.md says "At most two fix rounds" in total, with one Codex review owed afterwards. Fix: cap the total number of rounds at 3, and allow one extra round only when `-Reviewer codex` runs on a branch that claude has already reviewed. Or update AGENTS.md to say the cap is per reviewer.
3. **[nit]** scripts/review.ps1:73 — rule 1.2: when Codex fails, the log is searched for `quota` or `rate limit` anywhere in it. A different failure whose log contains one of those words (e.g. a quoted diff, or a network error mentioning a rate limit) would be treated as "out of quota" and quietly switch to the claude reviewer. Fix: match Codex's specific usage-limit error text, and print the last log lines when falling back so the reason can be seen.
4. **[nit]** .github/workflows/ci.yml:49 — rule 3.2 / 4.3: `DATABASE_URL` uses the `postgresql+psycopg` driver, but `psycopg` is not in `pyproject.toml`. It does nothing today because the alembic step is skipped and there are no integration tests yet. Once P1 adds them, the job will fail on import. Fix: add `psycopg[binary]` to the dependencies in the P1 PR (or now, under an `integration` extra), and document `DATABASE_URL` in `.env.example`.

### Notes
- The `export-openapi` CLI messages are in English. That's acceptable under rule 7.2 because the command is for developers and CI, not end users. Use Arabic if it ever becomes user-facing.
- `pytest -m integration -q || [ $? -eq 5 ]` is correct under the Actions bash shell (`$?` is pytest's exit code). Remove the exit-code-5 allowance once P1 adds real integration tests, so an empty test selection can't hide a misconfigured marker.
- `.githooks/pre-push` blocks `git push origin HEAD:main` and deleting `main`, which is the intent. It is only a local safeguard; turn on branch protection on GitHub as well.
- `docs/DESIGN.md` and `docs/archive/DESIGN_v1.md` are new in this diff, so the design has no earlier version on `main` to compare against. Check them as documents rather than against a design baseline.
- I did not run the review script itself (PowerShell and the `codex`/`claude` CLIs). Its fallback path (`limit` → claude) and the header saying a Codex review is still owed are untested. Test them once by hand before relying on them.
