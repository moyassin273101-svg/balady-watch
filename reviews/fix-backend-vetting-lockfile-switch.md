# Review: fix/backend-vetting-lockfile-switch

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...4b477b188b06 on 2026-12-12 23:08._

### Verdict
approve with nits

### Findings
1. **[minor]** scripts/dependency_gate.py:86 — rule 3.0: `npm_direct` unions `web/package.json` with the importers of **both** `web/pnpm-lock.yaml` and the repo-root `pnpm-lock.yaml` into one namespace, so a new direct dependency in one project is invisible if the same package name is already a direct dependency of a *different* project in the base revision (e.g. a root `pnpm-lock.yaml` project once the planned pnpm switch lands: `new = union(head) - union(base)` reports nothing for a package the root project already had). The old code compared each manifest with its own counterpart and would have flagged it; `pnpm_deps` already merges the importers *inside* one lockfile, and this change extends the merge across projects. Fix: keep the sets per project, not per repo — e.g. `web` = `web/package.json` ∪ importers of `web/pnpm-lock.yaml` (and the `web/*` importer of a root lock) and `root` = root `pnpm-lock.yaml` importers ∪ root `package.json`, then diff each side before and after; a lockfile appearing/disappearing within one project still adds nothing, as the tests require.

2. **[nit]** docs/DEPENDENCIES.md:14 — rule 1.1 (clarity of the documented rule): the added sentences are jammed onto one ~250-character line, and the "When this applies" paragraph now mixes the direct-dependency definition with the comparison mechanism and the transitive-package sentence in a single block, which makes the rule hard to read for PR authors. Fix: rewrap at the file's usual width and give "Switching the lockfile type is not a new dependency; the check compares the direct packages before and after (package.json plus the lock importers, one set per project)" its own short paragraph.

### Notes
- The fix itself is right and well covered: the npm→pnpm and pnpm→npm directions, a new dep during the switch (in `package.json` only, in the lock only, in both), and the unchanged transitive-only behaviour are all pinned by tests; function length, type hints and file size are within limits.
- Finding 1 cannot fire today (there is no root `pnpm-lock.yaml` or root `package.json` in the tree), so it is a latent weakness rather than a live bypass — but it becomes reachable exactly in the pnpm-switch scenario this PR is about. Worth a test for the root-lock path (`pnpm-lock.yaml` at repo root) while you are in this file; it is untested today.
- tests/test_dependency_gate.py:103 asserts `gate.problems(["npm:left-pad"], "## Summary")` is non-empty, which only re-checks the pre-existing missing-section path and says nothing about the lockfile switch; keeping it is harmless but it adds no coverage.
- The `added()` docstring "never by which lockfile exists" is slightly stronger than the code: a lock importer naming a package that `package.json` lacks (stale/inconsistent lock, or a workspace sub-project) is still reported as new. That is the conservative direction, so no action needed — just do not state it as a guarantee.
- Make sure `reviews/fix-backend-vetting-lockfile-switch.md` is committed with this round before the push (pre-push gate); it is excluded from this diff, so nothing to check here.
