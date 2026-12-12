# Review: chore/web-pnpm

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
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
