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

## API contract
- [ ] No API change
- [ ] API changed and `openapi.json` regenerated (`python cli.py export-openapi`)
- [ ] Breaking change for `web/` (describe below)

## MCP verification
<!-- AGENTS.md "MCP workflow (mandatory)". Give evidence (what was checked, numbers,
     screenshots described), or N/A with the reason. Name any server that was unavailable. -->
- [ ] Context7: docs checked for <libraries>
- [ ] Postgres: schema/data checked (or N/A + why)
- [ ] Playwright: screens/flows tested, roles used, console clean (or N/A + why)
- [ ] Chrome DevTools: console/network clean per changed screen, LCP where relevant (or N/A + why)
- [ ] semgrep: `security.ps1 -Only semgrep -Baseline origin/main`: new ERROR findings none, or each false positive explained per `docs/SECURITY.md`
- [ ] k6: p95/error rate before → after (or N/A + why)
- [ ] GitHub: CI green, PR-Agent and security alerts handled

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
