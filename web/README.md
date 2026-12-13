# Balady Watch — web

Next.js (App Router) + Refine + Tailwind frontend for Balady Watch. Arabic RTL first.
See `../docs/DESIGN.md` §6 for the screens and `../AGENTS.md` for team rules.

The package manager is **pnpm**, at the exact version in `package.json` `"packageManager"`.
Run it through corepack (it ships with Node.js 22 and 24; `gen:zod` and the tests need Node
22.18 or later, the generator's minimum): `corepack enable` once, then `pnpm`
is that version in this folder. Do not use `npm install`: there is no `package-lock.json`.

```powershell
corepack enable    # once per machine
pnpm install --frozen-lockfile
pnpm run dev        # http://localhost:3000
pnpm run lint
pnpm run typecheck
pnpm run build
pnpm test
pnpm audit         # CI blocks on high and critical (--audit-level high)
pnpm run gen:api    # regenerate src/types/api.d.ts from ../openapi.json
pnpm run gen:zod    # regenerate src/schemas/generated/zod.gen.ts (Zod schemas) from ../openapi.json
```

The API contract is `../openapi.json` (read-only for this folder).

## Dependencies (pnpm)

Settings are in `pnpm-workspace.yaml`; the supply-chain rules are in `../docs/SECURITY.md`
("Dependabot") and checked by `../scripts/pnpm_gate.py`.

- **Lockfile:** `pnpm-lock.yaml` (lockfileVersion 9), one YAML document. `pmOnFail: ignore`
  keeps pnpm 12 from adding its "boot" document, which the Dependabot gate does not read;
  corepack is what enforces the pnpm version.
- **Registry:** only `https://registry.npmjs.org/` (the default). No git, tarball, `file:` or
  `link:` dependency.
- **Build scripts:** a dependency's install script runs only if the package is in
  `allowBuilds`. The list is empty: no package needs one today. An install that meets an
  unlisted build script fails; review the package, then add it with the reason.
- **Release age:** `minimumReleaseAge` is 7 days, for new resolutions and for
  `pnpm install --frozen-lockfile` (it re-checks the lockfile). A security fix younger than
  7 days needs a `minimumReleaseAgeExclude` entry, decided by the owner.
- **Peer dependencies:** strict. The three exceptions in `peerDependencyRules` are the eslint
  plugins of `eslint-config-next`, which declare eslint 9 and run on 10.
- `@uipath/robot` stays pinned to an exact version (no `^`).
- Add or upgrade with `pnpm add <name>` / `pnpm update <name>`; a new package also needs the
  PR's "New dependency" section (`../docs/DEPENDENCIES.md`).

## Environment (`.env.local`)

Copy `.env.example` to `.env.local` and set the values **before** `pnpm run build`:

| Variable | Required for `pnpm run build` | Why |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | **yes** | the API the browser calls; also in the CSP `connect-src` |
| `NEXT_PUBLIC_S3_URL` | **yes** | presigned robot screenshots; the only extra origin in the CSP `img-src` |
| `NEXT_PUBLIC_KEYCLOAK_URL`, `_REALM`, `_CLIENT_ID` | no (local defaults) | browser sign-in |

A production build stops with a clear error if a required variable is missing or blank
(`src/lib/build-env.ts`, checked in `next.config.ts`). Set it and build again; never loosen
the CSP instead. `pnpm run dev` does not check.

Security headers and the CSP: `docs/SECURITY_HEADERS.md`. They are fixed at
`pnpm run build`, so a change to a `NEXT_PUBLIC_*` URL needs a new build.
