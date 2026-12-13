# Review: chore/web-pnpm

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash); round 3: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...655b82603fbf on 2026-12-12 20:34._

### Verdict
approve with nits

### Findings
1. **[nit]** web/package.json:4 — rule 2.4: The change modifies files within `web/` (`package.json`, `pnpm-lock.yaml`, `pnpm-workspace.yaml`, `README.md`, `docs/SECURITY_HEADERS.md`) alongside coordinator files (`.github/`, `scripts/`, `tests/`), which crosses the ownership boundary between Claude (coordinator) and OpenCode (`web/` owner). Fix: Note the package manager migration in the PR description under "Requests to other owners" and ensure OpenCode acknowledges the pnpm transition.

### Notes
- Clean transition from `npm` to `pnpm` using Node Corepack to strictly pin `pnpm@12.27.0`.
- Good security hardening in `web/pnpm-workspace.yaml` enforcing 7-day `minimumReleaseAge`, `strictPeerDependencies`, and a clean `allowBuilds: {}` policy.
- `scripts/security_report.py` and `scripts/security.ps1` properly handle `pnpm audit` JSON output and gate on High/Critical severities consistent with the existing npm audit policy.
- Test coverage for `security_report` and the `eslint_web` hook is well-updated and comprehensive.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...b16ca6b679f1 on 2026-12-13 09:29._

### Verdict
changes requested

### Findings
1. **[blocker]** scripts/hooks/eslint_web.py:30 — rule 1.1: `subprocess.run([eslint, *files], cwd=WEB, check=False)` fails on Windows with `OSError: [WinError 193] %1 is not a valid Win32 application`. On Windows, `shutil.which("eslint", path=...)` resolves to `eslint.cmd` in `web/node_modules/.bin`, but `subprocess.run` with `shell=False` uses Win32 `CreateProcessW`, which cannot execute `.cmd`/`.bat` files directly. Because the repository environment is Windows PowerShell (`CLAUDE.md`) and `--no-verify` is strictly forbidden (`AGENTS.md`), any commit touching staged files under `web/` will crash and be blocked. Fix: pass `shell=(sys.platform == "win32")` to `subprocess.run` (or run Node directly via `shutil.which("node")` with `WEB / "node_modules" / "eslint" / "bin" / "eslint.js"`), and accept `**kwargs` in `test_review_tools.py`'s `fake_run`.
2. **[major]** web/package.json:5 — rule 2.4: The diff touches files across both ownership domains: `web/` (owned exclusively by OpenCode) and `.github/`, `scripts/`, `tests/`, `docs/`, `AGENTS.md`, `CLAUDE.md` (owned by Claude Code). Per `AGENTS.md` ("Team and ownership"), agents must not edit files outside their area. Fix: document this cross-boundary migration under "Requests to other owners" in the PR description and ensure explicit owner approval for the cross-domain change before merge.
3. **[nit]** .github/workflows/security.yml:116 — rule 1.1: The `pnpm audit` step runs `corepack enable` without setting `COREPACK_ENABLE_DOWNLOAD_PROMPT=0`. In non-interactive CI environments where Corepack needs to fetch the pinned pnpm version, it can abort if the prompt is enabled. Fix: add `env: COREPACK_ENABLE_DOWNLOAD_PROMPT: "0"` to the step in `security.yml` (matching `scripts/security.ps1`).

### Notes
- Commits follow conventional prefixes cleanly, and the lockfile migration from `package-lock.json` to `pnpm-lock.yaml` preserves package integrity and resolutions.
- The `pnpm-workspace.yaml` supply-chain settings (`minimumReleaseAge`, strict peer dependencies, `allowBuilds: {}`) align well with `docs/SECURITY.md`.
- The `security_report.py` parser for `pnpm audit` and accompanying unit tests in `tests/test_security_report.py` handle error conditions and advisory data structures comprehensively.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...a1c62b9fba21 on 2026-12-13 09:37._

### Verdict
approve with nits

### Findings

1. **[minor]** `web/pnpm-workspace.yaml:7` — rule 1.1, and AGENTS.md "Security checks" (never disabled or weakened): `pmOnFail: ignore` switches off pnpm's own `packageManager` check — the file's own comment says so ("pnpm's own check is off so that `pnpm-lock.yaml` stays one YAML document"). What goes wrong: the guard exists only because `scripts/pnpm_lock.py` reads a single document; with it off, any pnpm on `PATH` proceeds — including a pnpm 9, which ignores `allowBuilds` and runs **every** dependency lifecycle script, and rewrites the lockfile in a shape the gate then refuses. So the two things the Dependabot gate leans on (`packageManager: pnpm@10+`, the empty `allowBuilds`) protect nothing except through the corepack shim. Fix: handle the extra document in the reader instead (an `importers`/`lockfileVersion`-bearing document is the lockfile; skip anything before it — `load()` in `scripts/security_report.py:132` already does exactly this for checkov), keep pnpm's check on, and add a test for a lockfile with a leading non-lockfile document.

2. **[minor]** `docs/SECURITY.md:154` — rule 1.1: the PR lands the switch, but the doc still describes it as future work ("**pnpm (planned switch; both lockfiles are supported until it lands)** … a follow-up then removes the npm rules"), still says `package-lock.json` is accepted (`:144`), and `:260` still reads "trivy and npm CRITICAL/HIGH/MEDIUM/LOW"; `docs/DEPENDENCIES.md:12` and `:36` likewise still say "`npm audit`" and "`web/pnpm-lock.yaml` after the planned switch to pnpm". A reader of the security doc now believes a lockfile no longer in the repo is still gated. Fix: state the switch as done (pnpm is the lockfile `web/` uses), point the npm rule text at the follow-up PR that removes `scripts/npm_lock.py`/the `package-lock.json` entry in `RULES`, and use "pnpm" in `:260` and `DEPENDENCIES.md`.

3. **[minor]** `scripts/security.ps1:147` — rule 1.2: `corepack pnpm audit --json 2>$null | Out-File …` discards stderr and never calls `Test-Ran`, unlike bandit, pip-audit, trivy and checkov in the same script. An audit that cannot run (corepack absent, registry refused, no lockfile) then surfaces only later as the generic "the report could not be read or the tool failed (empty report)" — the reason is gone. Fix: redirect stderr to `"$out\pnpm-audit.err"`, then `Test-Ran "pnpm audit" 1 "$out\pnpm-audit.err"` (`$LASTEXITCODE` is corepack's; above 1 means it crashed, 1 means "found something", as CI's `|| true` assumes).

4. **[minor]** `web/package.json:5` — rule 2.4: the diff edits `web/` (OpenCode's area) and `.github/`, `scripts/`, `tests/`, `docs/` (Claude's) in one branch, and nothing in the diff records the other owner's agreement. This is the same point rounds 1 and 2 raised; I am not treating it as a blocker because the migration cannot be confined to one area and the branch is a coordinated `chore/`. Fix: the owner records the cross-area decision (PR description under "Requests to other owners" or an owner-approve round), and the `web/` side (package.json, lockfile, workspace settings, README) is acknowledged by OpenCode before merge.

5. **[nit]** `web/README.md:18` — rule 1.1: "`pnpm audit  # CI blocks on high and critical (--audit-level high)`" — CI passes no `--audit-level`; the verdict comes from `scripts/security_report.py` (`.github/workflows/security.yml:136`), and a local `pnpm audit` exits non-zero from `low` upwards. Fix: say the gate is `scripts/security_report.py` (high/critical block), or add `--audit-level high` if that is meant to be the local habit.

6. **[nit]** `.github/workflows/security-weekly.yml:158` — rule 1.1: `pnpm start -p 3000` leaves `-p` to pnpm's own option parsing; `pnpm start -- -p 3000` (or `pnpm run start -- -p 3000`) passes it to `next start` unambiguously. Harmless today only because `next start` also defaults to 3000.

7. **[nit]** `scripts/security_report.py:8` — rule 1.1: the docstring still advertises `npm`, and `_npm` (`:87`) is now called by nothing (CI and `security.ps1` both use `pnpm`). Fix: either mark it as the legacy `package-lock.json` parser in one comment line, or drop it together with the npm rules in the follow-up named in finding 2.

### Notes
- The round-2 blocker on `scripts/hooks/eslint_web.py:30` is settled, not worked around: Windows `CreateProcess` does start a `.CMD` given by its full path, and `tests/test_review_tools.py:128` proves it with a real shim (exit 3 and the forwarded argument asserted) instead of a mock. Nothing to change.
- Coverage of the new behaviour is genuinely good: `_pnpm` error/severity/shape cases in `tests/test_security_report.py`, the whole-gate path in `tests/test_pnpm_gate.py` (including the base-copy and missing-module refusals), and `test_the_real_lockfile_and_settings_pass` reading the repo's own `pnpm-lock.yaml`, `package.json` and `pnpm-workspace.yaml` — that one is what keeps `web/pnpm-workspace.yaml` parseable by the gate as the settings file grows.
- The replacement of `npx` in the eslint hook removes the last place the hooks themselves depended on npm; `corepack`+`pin` in both workflows and in `scripts/security.ps1` keeps the tool version single-sourced from `web/package.json`.
- No file-size, secret, Arabic-copy, API-contract or migration item applies to this diff (`openapi.json` untouched; no new Python route, role or dependency).
- The PR body still needs the two MCP/screenshot lines that AGENTS.md asks for a `web/`-touching change (the `web/` screens are unchanged, so "N/A — package manager only, `pnpm run build` in the PR's Playwright/DevTools notes" with the CI run id is enough).
