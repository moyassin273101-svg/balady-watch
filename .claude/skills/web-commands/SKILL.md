---
name: web-commands
description: Install, run, lint, type-check, build, test and audit the web/ frontend with pnpm through corepack (never npm), add or upgrade a web dependency, and regenerate the API types from openapi.json.
---

# Web commands (`web/`, pnpm)

`web/` is owned by the frontend Claude Code session (worktree `balady-watch-web/`). The
backend session edits only the generated API outputs there, in a PR that changes
`openapi.json` (`src/types/api.d.ts`, and `src/schemas/generated/*.gen.ts` once `gen:zod`
exists; skill `api-change`); anything else it asks for under "Requests to other owners".
Details:
`web/README.md`; supply-chain rules: `docs/SECURITY.md` "Dependabot".

## Commands (in `web/`)
```powershell
corepack enable                    # once per machine: pnpm is then the version pinned in package.json
pnpm install --frozen-lockfile     # never `npm install`: there is no package-lock.json
pnpm run dev                       # http://localhost:3000
pnpm run lint
pnpm run typecheck
pnpm run build                     # needs .env.local first (below)
pnpm run start
pnpm test
pnpm audit                         # CI blocks on high and critical
pnpm run gen:api                   # regenerate src/types/api.d.ts from ../openapi.json
pnpm run --if-present gen:zod      # regenerate src/schemas/generated/*.gen.ts (once it exists)
```
`.env.local` (copy `.env.example`) **before** `pnpm run build`: `NEXT_PUBLIC_API_URL` and
`NEXT_PUBLIC_S3_URL` are required and fixed at build time; a missing one stops the build.
Never loosen the CSP instead (`web/docs/SECURITY_HEADERS.md`).

## Dependencies
- Add or upgrade with `pnpm add <name>` / `pnpm update <name>`; commit `package.json` and
  `pnpm-lock.yaml` together. A new direct package needs the PR's "New dependency" section,
  every box ticked (`docs/DEPENDENCIES.md`); the "Dependency vetting" check enforces it.
- Settings live in `pnpm-workspace.yaml`: registry npmjs only (no git, tarball, `file:` or
  `link:`), `allowBuilds` empty (an install script runs only for a listed package),
  `minimumReleaseAge` 7 days (a younger security fix needs the owner's
  `minimumReleaseAgeExclude`), strict peers, one-document lockfile (`pmOnFail: ignore`).
- `@uipath/robot` stays pinned to an exact version; its telemetry stays off.
- The pnpm version itself (`packageManager`) changes only by the owner's decision.

## Rules
- The pre-commit hook runs eslint on staged `web/` files with `web/`'s own config; if it
  says the tools are missing, run `pnpm install --frozen-lockfile` in `web/`.
- In the web worktree a bare `pip` may belong to another environment: use the repo's
  `.venv` explicitly (`uv pip install --python .venv/...`).
- `web/` reads `../openapi.json` and never edits it or mocks an endpoint against it.
- UI text is Modern Standard Arabic, RTL; authorization is never done by hiding a button.
- `web/` branches are written by Claude: their review round is non-Claude
  (skill `review-round`), and web changes owe the Playwright and DevTools steps
  (skill `mcp-workflow`).
