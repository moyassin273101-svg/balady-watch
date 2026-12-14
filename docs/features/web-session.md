# Web session (sign-in, tokens in memory, reload, sign-out)

| | |
|---|---|
| Status | built (web) |
| Last updated | 2026-12-13: tokens moved from sessionStorage to memory (`fix/web-token-memory`), checked in a browser as `licensing.manager` and `accountant` |
| Owners | web: frontend session · Keycloak realm and the API's token checks: backend session |
| Design | `docs/DESIGN.md` §7, §10; `docs/DECISIONS.md` 2026-12-06 (the API trusts only Keycloak access tokens) |

## 1. Purpose and user story
A user signs in once through Keycloak and works in the web app. Owner decision (2026-12-13):
**the user's tokens are never written to localStorage, sessionStorage or a cookie of the app.**
They live in the page's memory, so a script that reads web storage later, a shared PC profile or
a saved browser session finds no token. The price is that a reload or a new tab has to sign in
again; that happens silently while Keycloak's own session is alive.

## 2. Roles
Every role: the session is the same for all users. What a user may then do is decided by the
API (`require()` + branch scope), never by the web.

## 3. API endpoints
No platform endpoint changed. The browser talks to Keycloak (realm `deraah`, public client
`balady-web`, Authorization Code + PKCE):

| Call | When |
|---|---|
| `GET …/protocol/openid-connect/auth` (top-level redirect) | «تسجيل الدخول» |
| `GET …/auth?prompt=none` in a hidden iframe | after a reload, in a new tab, and for a renew without a refresh token |
| `POST …/token` (`authorization_code`, `refresh_token`) | after either sign-in; renew before expiry or after an API 401 |
| `GET …/logout?id_token_hint=…` (top-level redirect) | «تسجيل الخروج» |

Every API request carries the access token in the `Authorization` header only.

## 4. Data touched
| Where | What | For how long |
|---|---|---|
| Page memory (`InMemoryWebStorage`, `web/src/lib/oidc-session.ts`) | access, refresh and id token | until reload, tab close or sign-out |
| `sessionStorage` of the tab, key `oidc.<state id>` | sign-in state only: PKCE verifier, `state`, the path to return to. **No token** | from the redirect to Keycloak until the callback; removed by the library for the answered request and by `clearSigninState` for leftovers |
| `localStorage`, cookies of the app | nothing | — |
| Keycloak's cookies (`KEYCLOAK_IDENTITY`, `KEYCLOAK_SESSION`, `AUTH_SESSION_ID`, path `/realms/deraah/`) | Keycloak's SSO session; set and read by Keycloak only | Keycloak's session lifetime; ended by sign-out |

A user left in web storage by an older build is removed the first time the page loads
(`purgeStoredUsers`).

## 5. UI screens and states
| State | What the user sees |
|---|---|
| First visit, no Keycloak session | «جارٍ التحميل…» while the silent attempt is refused, then the sign-in screen. Measured locally: 1.5 s on the very first load, 0.4 s on a later one |
| Sign-in | Keycloak's page, then `/auth/callback` («جارٍ إكمال تسجيل الدخول…»), then the page the user came from |
| Reload, or a new tab, with a Keycloak session | «جارٍ التحميل…», then the app. **The sign-in screen does not appear.** Measured locally, six reloads over two users: the app's frame is on screen 337–482 ms after the navigation starts |
| Reload when Keycloak has no session, the iframe is blocked, or it times out (10 s) | the sign-in screen; one click on «تسجيل الدخول» |
| Access token about to expire, or an API 401 | renewed with the refresh token; the request is repeated once; nothing visible |
| Renew fails | sign-in screen with «تعذّر تجديد الجلسة. سجّل الدخول من جديد.» |
| «تسجيل الخروج» | memory cleared, Keycloak ends its session, back on the sign-in screen; a reload stays there |

**Several tabs.** Each tab has its own memory and signs in silently on its own when it opens;
tabs do not share tokens. Signing out in one tab ends the Keycloak session: the other tabs keep
working only until their access token expires (15 minutes in the dev realm, `accessTokenLifespan`), then their renew
is refused and they show the sign-in screen.

## 6. Tests that prove it
- `web/src/lib/oidc-session.test.ts` (real `UserManager` with the app's settings and recording
  storages): nothing is written to web storage when a user is stored or renewed; a second
  manager (a reload, another tab) has no user; nothing is left after `removeUser`; the
  sessionStorage holds the sign-in state only; `clearSigninState` removes every `oidc.` key and
  nothing else; `restoreUser` uses the memory first, signs in silently when it is empty, and
  returns null and clears leftovers when Keycloak refuses.
- Browser (Playwright MCP, production build, two users): §9.

## 7. Security notes
- The server stays the authority: the API verifies every access token (signature, issuer,
  audience, expiry) and applies roles and scope from its own database. Nothing here changes
  what a token allows.
- No token is logged or shown: the web has no logging of requests, and errors show the API's
  Arabic message only.
- Memory is not a vault: a script running in the page (XSS) can still use the session while
  the page is open. What this change removes is tokens at rest in the browser. The CSP
  (`web/src/lib/security-headers.ts`) is unchanged: `frame-src` already allows Keycloak and
  the app's own `/auth/silent-callback`, and `frame-ancestors 'self'` allows that page inside
  the app's hidden iframe. Seen in the browser: no CSP violation during silent sign-in.
- The return path in the sign-in state can be an email link (`/tasks/open?token=…`): that
  one-time link token sits in sessionStorage for the length of the Keycloak round-trip, as
  before, and is removed at the callback.

## 8. Known limits and follow-ups
- **Keycloak must be on the same site as the web app** (same registrable domain, e.g.
  `app.example.sa` and `sso.example.sa`). The silent sign-in reads Keycloak's cookie inside an
  iframe; browsers that block third-party cookies refuse it across sites. The user then gets
  the sign-in screen after every reload and one click signs them in (Keycloak still has its
  session). To decide with the deployment (owner, backend).
- If Keycloak is slow, the loading screen can last up to the 10 s iframe timeout before the
  sign-in screen appears.
- Signing out in one tab does not sign the other tabs out at once (see §5). Session
  monitoring (Keycloak's check-session iframe) would do it, with the same third-party-cookie
  dependency; not built.
- If Keycloak cannot be reached at sign-out, its session is not ended: the app shows the
  sign-in screen, but a reload signs in again silently once Keycloak is back (before this
  change the same case needed one click). On a shared PC, close the browser as well.
- Refresh tokens are still issued to the browser (in memory). Whether the pilot realm should
  rotate them or shorten their lifetime is a Keycloak setting (backend).

## 9. Browser check (2026-12-13)
Local demo stack, production build, `licensing.manager` and `accountant`. Storage dumps list
**keys only**. `tokenInStorage` compares the access token of a real API request with every
value in localStorage, sessionStorage and `document.cookie`, inside the page.

| Moment | localStorage | sessionStorage | App cookies | Token found in storage |
|---|---|---|---|---|
| Cold visit, sign-in screen | — | — | — | — |
| After sign-in | — | — | — | no |
| After three reloads | — | — | — | no |
| After a renew (API 401 forced once; the token changed) | — | — | — | no |
| Second tab | — | — | — | no |
| After sign-out | — | — | — | no |

"—" = empty. The only cookies in the browser are Keycloak's own, on Keycloak's path:
`AUTH_SESSION_ID`, `KC_AUTH_SESSION_HASH`, `KEYCLOAK_IDENTITY`, `KEYCLOAK_SESSION` while signed
in; the last two are gone after sign-out.

Requests to Keycloak seen:
- reload and second tab: `GET /auth` with `prompt=none`, then `POST /token`;
- forced renew: a second `POST /token`, then the API request is repeated and the page fills;
- sign-out: `GET /logout` with `id_token_hint`; the reload after it gets no session.

Screenshots (`docs/features/web-session/`): `01-cold-visit-sign-in`, `02-manager-signed-in`,
`03-manager-after-reload`, `04-manager-case`, `05-manager-signed-out`,
`06-accountant-signed-in`, `07-accountant-after-reload`, `08-accountant-case`,
`09-accountant-signed-out` (`.png`).
