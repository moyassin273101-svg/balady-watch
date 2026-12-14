## Summary
<!-- What changed and why. Link the DESIGN.md section / phase (P1, P2, ...). -->

**Phase:** <!-- e.g. P1 — Foundation -->

## Changes
<!-- Bullet list per commit or area. -->
-

## How to test
```powershell
pytest
```
<!-- Extra manual steps (docker compose, CLI commands, URLs). -->

## Feature handoff
<!-- Skill `feature-handoff`. A feature PR adds or updates docs/features/<feature>.md
     (template: docs/features/TEMPLATE.md) and links it here. Otherwise: "N/A: <why>". -->
- File: <!-- docs/features/<feature>.md, or N/A: refactor / tooling / docs -->

## API contract
- [ ] No API change
- [ ] API changed and `openapi.json` regenerated (`python cli.py export-openapi`), and the web outputs regenerated in `web/` (`pnpm run gen:api`, `pnpm run gen:zod` where it exists)
- [ ] Breaking change for `web/` (describe below)

## Security non-negotiables
<!-- AGENTS.md "Security non-negotiables": tick each rule the PR keeps, or write "N/A: <why>".
     A PR that breaks one is blocked (docs/REVIEW_CHECKLIST.md). -->
- [ ] 1. User input validated (Pydantic limits, content checks), never trusted
- [ ] 2. No authorization by hiding a button: the backend refuses
- [ ] 3. Every new/changed route has `require()`/`require_global()`/`get_principal` and narrows by `branch_scope` (`tests/test_route_guards.py`)
- [ ] 4. No database superuser used by the app
- [ ] 5. No password/token stored in plain text (SHA-256 for tokens)
- [ ] 6. No secret in the diff, logs or output (gitleaks green)
- [ ] 7. TLS for every new URL outside localhost
- [ ] 8. Rate limits kept on public/expensive endpoints
- [ ] 9. No stack trace, path or SQL in a response
- [ ] 10. Sensitive operations write `audit_log`
- [ ] 11. New dependencies vetted (section below), or no new dependency
- [ ] 12. Unauthorized-access tests for new routes/roles (`tests/test_authz_*.py`)

## New dependency
<!-- docs/DEPENDENCIES.md. Delete the boxes and write "None." if the PR adds no package to
     pyproject.toml or web/package.json. Otherwise name each package and tick every box: the
     "Dependency vetting" check fails on a new package missing here or an unticked box. -->
- Package(s): <!-- name, version, pip or npm, why it is needed -->
- [ ] Maintained (release in the last 12 months, more than one maintainer or an organization)
- [ ] License compatible (MIT/BSD/Apache-2.0/ISC/MPL-2.0/PSF-2.0; no GPL/AGPL/SSPL/unknown)
- [ ] No known vulnerability (`pip-audit` / `pnpm audit`, GitHub advisories)
- [ ] Popular and the real package (name checked for typosquatting, publisher verified)
- [ ] No install scripts / telemetry, or they are disabled and documented
- [ ] Version pinned or bounded; lockfile updated
- [ ] No existing dependency or the standard library already does it

## MCP verification
<!-- Skill `mcp-workflow` (AGENTS.md "MCP workflow (mandatory)"). Give evidence (what was checked, numbers,
     screenshots described), or N/A with the reason. Name any server that was unavailable. -->
- [ ] Context7: docs checked for <libraries>
- [ ] Postgres: schema/data checked (or N/A + why)
- [ ] Playwright: screens/flows tested, roles used, console clean (or N/A + why)
- [ ] Chrome DevTools: console/network clean per changed screen, LCP where relevant (or N/A + why)
- [ ] semgrep: `security.ps1 -Only semgrep -Baseline origin/main`: new ERROR findings none, or each false positive explained per `docs/SECURITY.md`
- [ ] k6: p95/error rate before → after (or N/A + why)
- [ ] GitHub: CI green, PR-Agent and security alerts handled

## Security review (Claude, extra layer)
<!-- Skill `pr-security-review`: Claude Code's /security-review on the branch diff, for every
     PR that changes code. Each finding fixed or justified. The author's own model: it never
     replaces the independent review below. Docs-only: "N/A: docs only". -->
- Command: <!-- /security-review (Claude Code <version>) on origin/main...<head sha> -->
- Findings: <!-- 0, or a numbered list: severity, file:line, fixed in <commit> / justified: why -->

## Codex review
- Review file: `reviews/<branch>.md`
- Rounds run: <!-- 1-3 (initial review + at most two fix rounds) -->
- Final verdict: <!-- approve / approve with nits / changes requested -->

### Summary of findings and fixes
<!-- What Codex raised and what was fixed. -->

### Remaining review findings
<!-- Anything not fixed after two rounds, with the reason. Write "None." if empty. -->

## Requests to other owners
<!-- Changes needed outside your ownership area (see AGENTS.md). Write "None." if empty. -->

## Checklist
- [ ] Branch is `feat/backend-*` / `feat/web-*` (or `fix/...`), not `main`
- [ ] Tests pass locally; new behavior has tests
- [ ] Only files in my ownership area changed (`AGENTS.md`)
- [ ] New env vars documented in `.env.example`
- [ ] Schema changes include an Alembic migration with `downgrade`
- [ ] I did not merge this PR myself
