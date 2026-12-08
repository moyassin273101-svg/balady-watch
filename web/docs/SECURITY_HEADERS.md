# Security headers and Content-Security-Policy (web)

Every page gets these headers from `next.config.ts` → `src/lib/security-headers.ts`
(references: OWASP Secure Headers Project, OWASP CSP Cheat Sheet). Tests:
`src/lib/security-headers.test.ts`.

| Header | Value |
|---|---|
| `Content-Security-Policy` | see below |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` |

## Headers are fixed at build time

`next.config.ts` `headers()` is written into the build, and `NEXT_PUBLIC_*` values are
inlined into the client bundle at build time. **Any change to `NEXT_PUBLIC_API_URL`,
`NEXT_PUBLIC_KEYCLOAK_URL` or `NEXT_PUBLIC_S3_URL` needs a new `npm run build`**;
restarting `npm run start` is not enough. A malformed URL fails the build.

## Origins the browser talks to

| Who | Origin | Used for | Directive |
|---|---|---|---|
| API | `NEXT_PUBLIC_API_URL` | fetch, case SSE stream, uploads, robot heartbeats | `connect-src` |
| Keycloak | `NEXT_PUBLIC_KEYCLOAK_URL` | discovery, token, userinfo | `connect-src` |
| Keycloak | same | silent renew iframe (starts on Keycloak) | `frame-src` |
| Keycloak | same | sign-in form | `form-action` |
| Our own pages | `'self'` | `/auth/silent-callback` inside the silent renew iframe | `frame-src`, `frame-ancestors` |
| Robot JS | `http://localhost:*` | `GET http://localhost:2323/GetPort`, then calls on the port the local robot listener returns | `connect-src` |
| Robot JS | `blob:` | the consent dialog (iframe and stylesheet built from blobs) | `frame-src`, `style-src` |
| S3 | `NEXT_PUBLIC_S3_URL` (optional) | presigned robot screenshots | `img-src` |

Robot JS facts come from the SDK source (`@uipath/robot` 1.3.3, `dist/utils/constants.js`:
`DEFAULT_PORT_DISCOVERY_DOMAIN = 'http://localhost'`, `DEFAULT_PORT = 2323`; the invoke
port is returned by `GetPort` at run time). The host is fixed; only the port is a
wildcard. The consent dialog's `@import` of Google Fonts is blocked on purpose (it falls
back to a system font). No Application Insights domain is allowed: telemetry is off in
`src/lib/robot-js.ts` and would be blocked anyway.

`frame-ancestors` is `'self'`, not `'none'`: the silent renew loads our own
`/auth/silent-callback` in an iframe of our own page; `'none'` would stop token renewal
and sign users out when the access token expires (15 minutes).

## Production vs development

Production:

```
default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' blob:;
img-src 'self' <S3>; font-src 'self'; connect-src 'self' <API> <KEYCLOAK> http://localhost:*;
frame-src 'self' <KEYCLOAK> blob:; frame-ancestors 'self'; object-src 'none';
base-uri 'self'; form-action 'self' <KEYCLOAK>
```

Development (`npm run dev`) adds `'unsafe-eval'` to `script-src` (React's dev error
stacks) and `'unsafe-inline'` to `style-src` (dev CSS injection). A test fails if either
reaches the production policy.

## Known gap: `script-src 'unsafe-inline'`

Next.js prerendered pages carry inline bootstrap scripts (`self.__next_f.push(...)`), so
`script-src 'self'` alone stops the app from hydrating. Until a nonce-based policy lands,
`'unsafe-inline'` stays in `script-src`. **Before the pilot:** a separate PR moves the
CSP to a per-request nonce in `src/proxy.ts` (`'nonce-…' 'strict-dynamic'`). Per the
Next.js CSP guide this needs dynamic rendering and does not work with prerendered shells,
so that PR must weigh `cacheComponents` / `partialPrefetching`.
