# Review: ci/backend-typecheck

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...5a624f720c76 on 2026-12-20 12:13._

### Verdict
`changes requested`

### Findings
1. **[major]** `scripts/typecheck.py:37` — rule 1.1: the baseline key is `(file, code, full mypy message)`, and many of those messages contain type names that come from installed third-party stubs, while the typecheck job installs `pyproject.toml`'s ranges unpinned (fresh `pip install -e ".[dev]"` in CI). Examples already in the committed baseline: `app/extractor.py` (`Item "BashCodeExecutionToolResultBlock" of "TextBlock | ThinkingBlock | ... | <7 more items>" has no attribute "text"`, from `anthropic>=0.40`, whose content-block union grows with releases), `api/ratelimit.py` (`limits.storage.base.Storage | limits.aio.storage.base.Storage`, `limits>=5.8,<6`), `app/services/license_dashboard.py` / `app/services/access.py` (SQLAlchemy `Row`/`Column`, `sqlalchemy>=2.0`). When a resolved stub changes its wording/members, the old keys become "fixed" and the reworded keys become "new": the job turns red on a PR that added no type error (and `scripts/dependabot_gate.py:212-215` fails the "Dependabot gate (CI + Security green)" status on any red check, while the owner's rule is not to merge a PR with a red check). Also mypy's `platform` defaults to the host OS and `[tool.mypy]` only pins `python_version`, so a baseline generated on Windows can differ from the Linux runner for any `sys.platform`-conditional code. Fix: make the check deterministic against its environment — add `platform = "linux"` to `[tool.mypy]` and have the `typecheck` job install with a pinned constraints file (kept beside `scripts/mypy_baseline.json` and regenerated with `--update`), or stop keying on version-sensitive stub text (e.g. strip the quoted union listing / key on file+code counts); document that a dependency bump changing stubs refreshes baseline + constraints together.

2. **[minor]** `tests/test_typecheck.py:1-58` — rule 8.1: only `parse`, `compare`, `load` and `dump` are tested; `main()` and `run_mypy()` — the actual contract of the gate (return 1 on a new error, return 0 on fixed-only, and `sys.exit("mypy did not run ...")` when mypy exits 2 or exits 1 with empty output, e.g. mypy not installed) — have no test. Fix: add tests monkeypatching `run_mypy`/`subprocess.run` for: new errors → `main([]) == 1`; fixed-only → `0`; returncode 2 or (1, empty stdout) → the "mypy did not run" message.

3. **[minor]** `scripts/typecheck.py:66-69` — rule 1.1: `--update` unconditionally rewrites the baseline and returns 0, including when the fresh output contains more errors than the committed baseline, so the "never grow the baseline to pass it" rule rests entirely on a human reading a ~370-entry JSON diff. Fix: in `--update`, compare with the current baseline first, print the new keys and exit 1 (or require an explicit `--allow-growth`) when the total error count grows.

### Notes
- The PR body (not in the diff) must carry the `## New dependency` section vetting `mypy 2.5.0 (pip)` per `docs/DEPENDENCIES.md` — `dependency-vetting.yml` fails the PR without the `- Package(s):` line and ticked boxes — and the `MCP verification` section; `.github/workflows/ci.yml` is a security control, so this needs a non-Claude round and no owner approval (satisfied by this non-Claude review, not by an owner round).
- `.mypy_cache/` (created at the repo root by the newly documented `python scripts/typecheck.py`, `cwd=ROOT`) is not in `.gitignore`; add it (`.ruff_cache/` is likewise missing).
- `docs/LAYOUT.md` ("The tree", `scripts/` entry) does not list `scripts/typecheck.py` / `scripts/mypy_baseline.json`, although that file says a PR that adds a module adds its line.
- Baseline `var-annotated`/`arg-type` messages embed source names (`Need type annotation for "q"`, `Argument 3 to "can" of "Principal"`), so renaming a variable/function or moving code to another file turns a baselined error into a "fixed" + "new" pair at unchanged total; expect this noise on refactors (or drop the quoted names from the key).
