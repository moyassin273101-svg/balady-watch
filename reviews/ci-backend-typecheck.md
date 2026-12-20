# Review: ci/backend-typecheck

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...efb3a7905394 on 2026-12-20 12:22._

### Verdict
`changes requested`

### Findings
1. **[major]** `pyproject.toml:45` — rule AGENTS.md "Security non-negotiables" 11 / checklist 3.0 and 7: `mypy==2.5.0` is a **new direct dependency** in the `dev` extra. `scripts/dependency_gate.py` `python_deps()` reads `[project.optional-dependencies]` too, so `dependency-vetting.yml` fails ("not vetted") unless the PR body carries `## New dependency` naming `mypy` on a `Packages:` line with the checklist box ticked and the pip-audit result recorded (`docs/DEPENDENCIES.md`). The body is not in the diff, so I cannot see the section; a red `New dependencies are vetted` check blocks merge. Fix: add/confirm the `## New dependency` section in the PR body (package, version, `pip`, why needed, pip-audit clean, license MIT, maintained by the mypy organisation, no import-time scripts) — the vetting record must live there, not in the conversation.

2. **[minor]** `scripts/typecheck.py:81` — rule checklist 1.2: `update()` refuses growth only by the **total** `sum(found.values()) > sum(old.values())`, so a same-size swap (fix one old error, introduce a different one in the same file with the same code+shape) or any mixed composition is written silently and the run only prints the new total. Fix: compare old and found and print/refuse the keys that are *new* (not just the total) unless `--allow-growth` is given, e.g. `new, _ = compare(old, found)` and refuse when `new` and not `allow_growth`.

3. **[nit]** `tests/test_typecheck.py:44` — rule checklist 8.1: the type-name change is not actually applied: the JSON line stores `\"int\"`, so `.replace('"int"', '"A | B | C"')` never matches (the 5-char `"int"` with a bare closing quote does not occur in the escaped text). The test still passes and only exercises a renamed quoted *function* name. Fix: `.replace('\\"int\\"', '\\"A | B | C\\"')`, or build the changed line with `_line(...)` from a new message.

4. **[nit]** `scripts/typecheck.py:5` — the docstring says the shape has "no line numbers and no type or variable names", but only quoted parts are replaced: keys such as the committed `app/services/supersede.py` `misc` entry (`List comprehension has incompatible type List[Column[int]]; expected List[int]`) keep concrete type names, so a stub/SQLAlchemy change there is reported as a new error (and the next baseline stays half-name-based). Fix: soften the docstring ("quoted parts only; messages without quotes are matched literally") or also strip unquoted `Type[...]`/`List[...]` expressions.

5. **[nit]** `tests/test_typecheck.py:11-12` — rule checklist 2.1/8.2: the test mutates `sys.path` at import time (`sys.path.insert(0, ... "scripts")`) to `import typecheck`, unlike every other script test (`from scripts import ci_paths`, `instruction_files`, ...). Fix: `from scripts import typecheck`, which drops the `sys.path` side effect and the `# noqa: E402`.

6. **[nit]** `scripts/typecheck.py:93` — CLI robustness: `main()` only tests membership of `"--update"` / `"--allow-growth"`, so a typo (`--updte`, `--allow-grow`) silently runs the plain check or is ignored, and `load(BASELINE)` on line 95 raises a bare `FileNotFoundError` traceback if the committed baseline is missing. Fix: reject unknown arguments with a usage message (exit 2), and check `BASELINE.exists()` with a clear message.

7. **[nit]** `docs/REVIEW_BACKLOG.md:45` and `.gitignore:10` — rule 7.5 (one logical change per commit): the #118 backlog item (about `tests/test_authz_scope.py`, unrelated to the type check) is bundled in commit `3d77255` with the `docs/COMMANDS.md` line, and `.ruff_cache/` in `.gitignore` is unrelated to mypy. Fix: keep such drive-by hunks in their own commit (or drop them from this PR).

### Notes
- Confirm the "Type check" job is green on the PR head: the baseline was produced on Windows with `platform = "linux"` set, while CI installs only `.[dev]` (no `observability` extra) on Ubuntu. A package or stub difference between the author's environment and `pip install -e ".[dev]"` will show up as "new" keys and force regenerating the baseline in a CI-matched environment.
- Residual risk of the shape key (documented trade-off): errors of the same `(file, code, shape)` are indistinguishable, so in files with counts > 1 (e.g. `app/services/engine.py` `assignment` ×7) fixing one and adding one passes; and nothing in CI prevents a hand-edited or `--allow-growth` baseline — only the review of the `scripts/mypy_baseline.json` diff does. The comment in `ci.yml` ("never grow the baseline") is a comment, not an enforcement.
- PR body items for a tooling PR: `## New dependency` (finding 1), "MCP verification", "Security review (Claude, extra layer)" (scripts + a workflow changed), and `docs/features/` N/A with the reason (tooling). The workflow change is a security control: non-Claude round only, no owner approval instead; the code fix `efb3a79` after round 1 (`37eebfc`) needs round 2 before push.
- Branch `ci/backend-typecheck` is outside the branch prefixes AGENTS.md "Branches" / `docs/REVIEW_GATE.md` allow (`feat|fix/backend-*`, `docs|chore/backend-*`); the tooling prefix for this change is `chore/backend-typecheck`. `ci:` is a commit prefix only.
- `tests/test_public_repo_workflows.py` (job count 8, non-required type check, `run: python scripts/typecheck.py`) and `tests/test_instruction_files.py` (the new `` `scripts/mypy_baseline.json` `` reference in the skill) are consistent with the change; the CI job has no path filter and no `if:`, as the skill requires for a non-required job.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...0d4938ce7a3f on 2026-12-20 12:26._

### Verdict
`approve with nits`

### Findings
1. **[nit]** `scripts/typecheck.py:82` — rule 1.1: `update()` distinguishes "no baseline yet" from "baseline exists" by truthiness of `old` (`if old and new and not allow_growth`), so an existing-but-empty baseline (a committed `[]` or a keyless file) writes any currently found errors without refusing, silently bypassing the "refuses any new key" rule that the rest of the function implements. Fix: gate the refusal on the file existing, not on `old` being non-empty — e.g. compute `new, _ = compare(old, found)` and refuse when `BASELINE.exists() and new and not allow_growth`; only the genuinely missing baseline (first generation) skips the check.
2. **[nit]** `scripts/typecheck.py:11-12` — rule 7.2 (docs in English, accurate): the docstring still describes `--allow-growth` as "a library bump that changes how many errors mypy reports", but after the round-2 change every new *key* needs it, including a stub that only rewords a message shape with the same or a lower total count. Fix: say "a library bump that changes the message shapes or the counts mypy reports".
3. **[nit]** `docs/REVIEW_BACKLOG.md:45` and `.gitignore:5-7` — rule 7.5: still bundled unrelated hunks: the #118 backlog item (about `tests/test_authz_scope.py`'s fixture) rides with the type-check docs, and `.ruff_cache/` sits in the commit about the baseline's LF line endings. Fix: move each to its own commit/PR (or drop them here); previously raised as round-2 nit 7.

### Notes
- The PR body is still what gates merge here: `## New dependency` must name `mypy 2.5.0 (pip)` on a `Package(s):` line with the checklist box ticked (`docs/DEPENDENCIES.md`; `dependency-vetting.yml` fails otherwise). The vetting text in the `docs/DECISIONS.md` row records the choice, not the PR-body record. Also needed: "MCP verification" and "Security review (Claude, extra layer)"; workflow change = security control, so non-Claude round, no owner approval.
- Residual effect of the shape key: a new error whose `(file, code, message shape)` already exists in the baseline passes until its count exceeds the stored count (e.g. `app/services/robots.py` `assignment` ×16, `api/main.py` `arg-type` ×19). Documented in the docstring, so not a finding, but a class of new errors this gate cannot see.
- One message keeps concrete unquoted types: `app/services/supersede.py` `misc` (`List[Column[int]]; expected List[int]`). A SQLAlchemy stub change reads as one fixed + one new key and turns the job red; regenerate then with `--update --allow-growth` and say why in the PR.
- This is the third AI round for the branch (`reviews/ci-backend-typecheck.md` has rounds 1 and 2; round 2's major, the PR-body vetting, is not visible in the diff). A further code fix after this round needs the owner. The branch name `ci/backend-typecheck` still does not match the allowed prefixes (`docs|chore/backend-*`); if renamed, the review file name must follow.
