# Review: chore/web-pnpm

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: gemini (gemini/gemini-3.8-flash)  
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
