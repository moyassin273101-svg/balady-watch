# Review: feat/backend-review-gate

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 1 moved to gemini/gemini-3.8-flash:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached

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
