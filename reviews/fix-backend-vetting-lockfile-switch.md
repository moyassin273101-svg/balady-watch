# Review: fix/backend-vetting-lockfile-switch

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...1c2128d2c59a on 2026-12-12 23:12._

### Verdict
`approve with nits`

### Findings
1. **[nit]** scripts/dependency_gate.py:101 — rule 1.1 (clarity/edge cases): the fallback `npm_direct(base)` is recomputed inside the `for lock in PNPM_LOCKS` loop, and each call re-runs `git show` for `web/package.json` and both lockfiles, so a base without a pnpm lock issues up to six identical subprocesses (and re-reads `old` a second time). Fix: compute the base's direct packages once before the loop (`base_direct = npm_direct(base)` or a small memoized helper) and reuse it for both locks.
2. **[nit]** scripts/dependency_gate.py:82-94 — rule 1.1: the docstring/comment says the new lockfile "is compared with the direct packages the base already had", but the value is the **union across every project** of the base (`web/package.json` ∪ importers of both lockfiles). For a lockfile that appears in a project that had nothing before (e.g. a new root `pnpm-lock.yaml`), a package that was another project's direct dependency is therefore not reported, which is the per-project case round 1 raised and the test at tests/test_dependency_gate.py:125-126 now asserts as intended. Vetting is per package name, so this is not a bypass, but the wording hides the decision. Fix: say "the union of the base's direct packages (all projects)" in the `npm_direct` docstring and the module header, so the exception is explicit rather than implied.
3. **[nit]** docs/DEPENDENCIES.md:17 — rule 1.1: "each manifest is compared with its own copy in the base branch" is stated as the general rule and only then qualified, so a reader can take it as a guarantee the code does not give for a lockfile the base lacks; the paragraph also names only the npm → pnpm direction while the code and tests cover pnpm → npm too. Fix: reword as "a lockfile the base has is compared with its own copy; one the base does not have (either direction of the npm ↔ pnpm switch) is compared with the union of the direct packages the base had", keeping the existing wrap width.
4. **[nit]** tests/test_dependency_gate.py:114-126 — rule 8.1: the new-lockfile path is exercised only by mutating one fixture in place (deleting the base root lock), and every other test creates one lockfile at a time. The combination a real pnpm migration produces - both `web/pnpm-lock.yaml` and the root `pnpm-lock.yaml` new in the same PR, with one package not in the base's direct set - is untested. Fix: add a case with both head lockfiles present and no base lockfiles, asserting the added package is reported while the shared ones are not.

### Notes
- The round-1 blocking concern is closed for lockfiles that exist in the base: commit 1c2128d compares each lock with its own base copy, and tests at lines 105-124 pin both the "new dep in an existing lock" and the "new in one project, already in another" cases.
- Behavioural regression check: nothing gets stricter-path weaker - the old code already compared existing locks with their own base copy, so the only change is the new-lock fallback, which is the false positive this branch is about.
- File size and function length are within limits (`scripts/dependency_gate.py` 154 lines, test file 188, longest new function 13 lines); type hints are complete; commits use conventional prefixes.
- Process: this round must cover commit 1c2128d (a code commit after round 1, which stopped at 4b477b1); append it to `reviews/fix-backend-vetting-lockfile-switch.md` and commit it before pushing, or the pre-push gate refuses. This is round 2 of the 3 allowed.
- `.github/workflows/dependency-vetting.yml` runs the **base** copy of the gate, so this fix only takes effect for PRs opened after it lands on `main` - the pnpm-switch PR must branch from a `main` that contains it.
