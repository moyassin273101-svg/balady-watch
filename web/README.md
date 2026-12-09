# Balady Watch — web

Next.js (App Router) + Refine + Tailwind frontend for Balady Watch. Arabic RTL first.
See `../docs/DESIGN.md` §6 for the screens and `../AGENTS.md` for team rules.

```powershell
npm ci
npm run dev        # http://localhost:3000
npm run lint
npm run typecheck
npm run build
npm run gen:api    # regenerate src/types/api.d.ts from ../openapi.json
```

The API contract is `../openapi.json` (read-only for this folder). Pages currently run on
mock data in `src/mocks/`.

Security headers and the CSP: `docs/SECURITY_HEADERS.md`. They are fixed at
`npm run build`, so a change to a `NEXT_PUBLIC_*` URL needs a new build.
