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

`X-Powered-By` is not sent (`poweredByHeader: false` in `next.config.ts`; found by the
weekly ZAP scan). Tests: `src/lib/next-config.test.ts`.

## Not set on purpose: `Cross-Origin-Embedder-Policy`

COEP (`require-corp` or `credentialless`) is **not** sent. With COEP, every cross-origin
iframe must itself answer with a matching `Cross-Origin-Embedder-Policy` (and
`Cross-Origin-Resource-Policy`) header, and `credentialless` does not relax that for
iframes. The silent renew loads Keycloak's authorize endpoint in a hidden iframe;
Keycloak does not send those headers, so the browser would block the frame, the token
would stop renewing and users would be signed out when the access token expires
(15 minutes). Cross-origin resources such as presigned S3 screenshots would also need
CORP. COEP only matters for cross-origin isolation (`SharedArrayBuffer`, precise
timers), which the web does not use. A test fails if the header is added.

## Headers are fixed at build time

`next.config.ts` `headers()` is written into the build, and `NEXT_PUBLIC_*` values are
inlined into the client bundle at build time. **Any change to `NEXT_PUBLIC_API_URL`,
`NEXT_PUBLIC_KEYCLOAK_URL` or `NEXT_PUBLIC_S3_URL` needs a new `npm run build`**;
restarting `npm run start` is not enough. A malformed URL fails the build, and so does a
missing or blank `NEXT_PUBLIC_API_URL` or `NEXT_PUBLIC_S3_URL` (`src/lib/build-env.ts`):
without the S3 URL the CSP would block every robot screenshot.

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
| S3 | `NEXT_PUBLIC_S3_URL` (required to build) | presigned robot screenshots | `img-src` |

Robot JS facts come from the SDK source (`@uipath/robot` 1.3.3, `dist/utils/constants.js`:
`DEFAULT_PORT_DISCOVERY_DOMAIN = 'http://localhost'`, `DEFAULT_PORT = 2323`; the invoke
port is returned by `GetPort` at run time). The host is fixed; only the port is a
wildcard. The consent dialog's `@import` of Google Fonts is blocked on purpose (it falls
back to a system font). No Application Insights domain is allowed: telemetry is off in
`src/lib/robot-js.ts` and would be blocked anyway.

`frame-ancestors` is `'self'`, not `'none'`: the silent renew loads our own
`/auth/silent-callback` in an iframe of our own page; `'none'` would stop token renewal
and sign users out when the access token expires (15 minutes).

## Robot JS consent dialog (shown degraded, by decision)

The first time a browser talks to the local robot, the SDK's `GetPort` call answers 401
and the SDK shows its own consent dialog: an iframe built from `blob:` URLs, which
inherits this page's CSP. Measured on `/robots` (production build):

| Blocked | Count | Why | Effect |
|---|---|---|---|
| `img-src data:` | 2 | the two help screenshots are `data:image/png` | empty image boxes in steps 1 and 2 |
| `style-src-attr` inline | 6 | `style="…"` attributes in the SDK's HTML | some layout is lost |
| `https://fonts.googleapis.com` | 1 | the dialog's `@import` of Noto Sans | system font instead |

**Owner decision (2026-12-09): the policy is not widened for it.** The dialog still works:
the title and the access code are shown, and consent itself is granted in UiPath
Assistant (the SDK opens a `uipath-web://` link; the user checks the code and clicks
*Allow*). Per UiPath's Robot JS user guide, consent is then remembered for 30 days, in a
browser cookie (clearing cookies brings the dialog back).

**The fix is to allow the platform on the robot operator's PC, so the dialog never
shows.** In the SDK (`dist/sdk/robotSDK.js`, `showConsentCode`) the overlay is shown only
when the local listener does not report the page's domain as allowed
(`X-UIPATH-DOMAIN-ALLOWED`). UiPath's machine setting for that is the environment
variable `UIPATH_ROBOTJS_ALLOWLIST` (`docs/DECISIONS.md`, 2026-12-07;
`docs/rpa/BALADY_ROBOT_CONTRACT.md` setup step 4).

Steps (IT, on each robot operator PC, as administrator):

1. Take the exact origin users open, for example `https://balady.example.com`
   (scheme + host + port if any, no path).
2. Set it as a machine (system) environment variable, in an elevated PowerShell:

   ```powershell
   [Environment]::SetEnvironmentVariable("UIPATH_ROBOTJS_ALLOWLIST", "https://balady.example.com", "Machine")
   ```

   or *System Properties → Environment Variables → System variables → New*.
3. Restart the PC (or at least the UiPath Robot service and UiPath Assistant) so the robot
   reads the new variable.
4. Check: open `/robots` in the platform. The "هذا المتصفح" check should reach the robot
   with no consent dialog, and the browser's network log should show `GetPort` on
   `http://localhost:2323` without a 401.

**Not confirmed** (UiPath's public pages read on 2026-12-09, the Robot JS admin guide,
the SDK specifications and the Robot JS user guide PDF, do not describe the variable):
the value format for several entries (separator), whether a full URL or an origin is
expected, and whether a service restart is enough or a reboot is needed. Confirm them
with UiPath support or in the first spike on a robot PC, then update this section. If
the dialog still shows after these steps, the fallback is one-time consent in UiPath
Assistant (above), not a wider CSP.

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
