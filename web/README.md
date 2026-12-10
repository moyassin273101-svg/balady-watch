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

The API contract is `../openapi.json` (read-only for this folder).

## Environment (`.env.local`)

Copy `.env.example` to `.env.local` and set the values **before** `npm run build`:

| Variable | Required for `npm run build` | Why |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | **yes** | the API the browser calls; also in the CSP `connect-src` |
| `NEXT_PUBLIC_S3_URL` | **yes** | presigned robot screenshots; the only extra origin in the CSP `img-src` |
| `NEXT_PUBLIC_KEYCLOAK_URL`, `_REALM`, `_CLIENT_ID` | no (local defaults) | browser sign-in |

A production build stops with a clear error if a required variable is missing or blank
(`src/lib/build-env.ts`, checked in `next.config.ts`). Set it and build again; never loosen
the CSP instead. `npm run dev` does not check.

Security headers and the CSP: `docs/SECURITY_HEADERS.md`. They are fixed at
`npm run build`, so a change to a `NEXT_PUBLIC_*` URL needs a new build.
