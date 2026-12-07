# Review: feat/web-robot-panel

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: claude (claude/claude-sonnet-5-5); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...3a0019e5da09 on 2026-12-07 23:48._

### Verdict
changes requested

### Findings
1. **[major]** web/src/lib/robot.ts:11 and web/src/app/robots/page.tsx — rule 6.1 / 1.1: the web calls `POST /tasks/{id}/robot-run` and `GET /robots/diagnostics`, and `RobotHeartbeat` posts to `/abandon`. None of these are in `openapi.json` or the regenerated `api.d.ts`. The commit message says "real API endpoints", but the endpoints don't exist yet, and the diagnostics call fails with a 404 on every poll. `ABANDON_PATH` is declared but unused. The heartbeat also sends `sendBeacon` to `${API_URL}/abandon` with no auth header, so it can never be authorized. Fix: remove the robot panel, heartbeat and run button until the backend publishes the endpoints in `openapi.json`. Alternatively, label them clearly as demo and do not call the API.

2. **[major]** web/src/components/robot/robot-heartbeat.tsx:20 — rule 1.1: the `/robots` page mounts the heartbeat (which calls diagnostics every 15 s). The page also fetches diagnostics itself and discards the payload, showing only a "loaded" message. This is dead functionality that produces constant failing requests and silently swallows the errors. Fix: drop the heartbeat, or make it surface its failures and render the diagnostics.

3. **[major]** web/src/components/robot/robot-run-button.tsx:19 — rule 3.4 / 2.1: the run button is gated in the UI by `canRunRobot(me)`, which checks `roles` and `permissions`. It also assumes a `robot_operator` role and a `robots:run` permission that may not exist in `app/authz.py`. The contract already carries `TaskOut.can_run_robot`, which is the authoritative flag. It also calls `getMe()` once per button, which is an N+1 pattern. Fix: use `task.can_run_robot` and drop `getMe` from the button. Also confirm the server enforces the permission.

4. **[major]** web/src/app/tasks/task-inbox.tsx:1 — rule 1.2: the file now starts with a BOM, and the bullet characters have been corrupted into mojibake (`â€¢`). This ships garbled UI text. A stray trailing blank line was added too. Fix: restore the UTF-8 text without a BOM and use `•` as before.

5. **[major]** web/src/app/tasks/task-inbox.tsx:21 and web/src/types/provisional.ts:`MyTask` — rule 1.1: the task inbox still runs on mock data and no longer filters by the current user. It now displays hard-coded rows under real login. The "demo" badge helps, but `useUpdate` mutations only change an in-memory mock. The "Mark done" button still looks real to a signed-in user. `provisional.ts` also has a mis-indented `asset_kind` line. Fix: disable the submit action while the data is mock, or call the real endpoint. Fix the indentation.

6. **[minor]** web/src/lib/oidc.ts and web/src/providers/auth-provider.tsx:57 — rule 3.4: `login` passes `window.location.pathname` as OIDC `state`. The callback only accepts values that start with `/` and not `/auth/`, but `//evil.com` also starts with `/`. `router.replace("//evil.com")` is a protocol-relative open redirect. Fix: also reject `startsWith("//")` and any backslash.

7. **[minor]** web/src/providers/auth-provider.tsx:36 — rule 1.2: `loadUser` treats every error as "unauthenticated" and shows the message. A transient 500 or network failure after a valid login then drops the session UI. Only a 401 removes the user, which is correct. Fix: keep the state on non-401 errors, or offer a retry.

8. **[minor]** web/src/app/auth/silent-callback/page.tsx — rule 1.1: `AppShell` returns bare children for `/auth*`, but `AuthProvider` still runs `loadUser` and registers events inside the silent-renew iframe. This can trigger duplicate `getMe` calls and race conditions on `userLoaded`. Fix: skip the provider's effects on `/auth/*` paths.

9. **[minor]** web/src/lib/api.ts and web/src/providers/hybrid-data-provider.ts:`custom` — rule 1.1: `listAssets`/`listCases` ignore the `X-Total-Count` header when it is `null`, and fall back to `data.length`, which breaks pagination silently. The `getList` for `branches` and the kanban use `BOARD_LIMIT = 200`, so more than 200 cases are silently truncated. The UI shows "total" from the header but renders only 200. Fix: surface the truncation or paginate.

10. **[minor]** web/src/app/assets/page.tsx:`KINDS` — rule 1.1: the filter lists `balady, civil_defense, commercial_register, signboard, other`, matching the contract enum. The i18n keys `assetKinds.maintenance_contract` and `cleaning_contract` are still used elsewhere. The mock case and detail screens use string kinds, so unknown kinds fall back to the raw key and show English identifiers to users. Fix: confirm the keys exist in `ar.json`, and fall back to a localized "other".

11. **[minor]** web/src/lib/robot.ts:5 — rule 7.2: comments and docstrings are in German and Arabic (`Nachricht gesendet…`, Arabic doc comments). Code comments must be English. This also applies to `robot-heartbeat.tsx`. Fix: translate the comments into English.

12. **[minor]** web/src/mocks/case-detail.test.ts (deleted) — rule 8.1: the tests for `buildCaseSteps` were removed, and the new `buildSteps` and `timelineState` in `case-detail.tsx` have no tests. No tests were added for `apiFetch`/`errorMessage`, `buildQuery`, `canRunRobot`, `hybrid-data-provider`, or the callback `returnTo` validation. Fix: add vitest tests for these.

13. **[nit]** web/src/app/cases/[id]/case-detail.tsx:`buildSteps` — `type: task.step_type as StepType` is a redundant cast. The `isCurrent` check by name can mark two steps active if names repeat. Compare `seq` instead.

14. **[nit]** web/src/lib/kpi.ts — the helpers `countInRenewalWindow`, `countActiveCases`, `countOverdueTasks` and `countWaitingOnHumans` are no longer used by the dashboard. Remove the dead code, or keep it and make sure its tests still pass.

### Notes
- `package.json` adds `oidc-client-ts`, and the lock file is updated consistently. Tokens in `sessionStorage` are acceptable for a PKCE public client.
- `api.d.ts` appears to be regenerated from the current `openapi.json`. That is fine, but no `openapi.json` change is in this diff, so it must already exist on main.
- `.env.example` documents the new `NEXT_PUBLIC_KEYCLOAK_*` variables, which satisfies rule 3.2.
- I reviewed from the diff and the checklist. I did not run the test suite or lint.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...be04464ac29f on 2026-12-07 23:52._

### Verdict
`changes requested`

### Findings

1. **[major]** web/src/app/tasks/task-inbox.tsx:~108 and web/src/providers/hybrid-data-provider.ts (`update`/`tasks`) — rule 1.2: the "mark done" action on the mock tasks list still looks real, yet it only mutates in-memory data. The demo badge was added, but a submit still shows "success" and the task moves to `submitted`. An accountant could believe a payment or renewal step was reported to the platform. Fix: disable the submit button, or show an explicit "demo, not saved" result, until `PATCH /tasks/{id}` exists. The `tasks.title` badge alone is too weak.

2. **[major]** web/src/lib/api.ts:`apiFetch` and web/src/providers/hybrid-data-provider.ts — rule 1.2 / 3.4: the Refine `getList`/`getOne` calls reject with an `ApiError` carrying an Arabic message, but a 401 is never handled outside `AuthProvider.loadUser`. Once the token expires mid-session and silent renew fails, `getAccessToken` returns null and requests go out unauthenticated. Pages then show a 401 message instead of returning to the login screen. Fix: on a 401 in `apiFetch`, call `userManager.removeUser()` and notify `AuthProvider` (or add a Refine `onError` handler) so the UI returns to unauthenticated.

3. **[major]** web/src/app/robots/page.tsx and web/src/components/robot/robot-run-button.tsx — rule 2.4 / 1.1: the robot panel is a placeholder page with a permanently disabled button (`taskId={0}`, `canRunRobot={false}`). It is added to the main nav, and the commit title says "real API endpoints". The `RobotRunButton` also calls `alert()` and ignores `taskId`. It ships dead UI in the production nav. Fix: remove the nav entry and page until P2.2, or mark it clearly as demo. Don't call `alert()`. Check that the "robot" screens fall in the web owner's area under AGENTS.md.

4. **[minor]** web/src/app/assets/page.tsx:filters / hybrid-data-provider.ts:`listAssets` — rule 1.1: the `kind` dropdown offers only `balady`, `civil_defense`, `commercial_register`, `signboard` and `other`, matching the API enum. But `AssetItem.kind` is free text, so maintenance and cleaning contracts have no filter option. The old `AssetKind` type also dropped those two values, and `assetKinds.*` labels may be missing. Fix: confirm the API's actual kinds and either add them or document the limit.

5. **[minor]** web/src/app/assets/page.tsx — rule 1.1: pagination is clamped by `Math.max(1, ceil(total/PAGE_SIZE))` but `page` is not reset or clamped if `total` shrinks after a refetch (e.g. data changes). The page can then be out of range and show "none". Fix: clamp `page` to `pages` in an effect.

6. **[minor]** web/src/lib/oidc.ts — rule 3.2: `.env.example` documents the three Keycloak variables, but the defaults are hard-coded as `localhost:8180`. This is fine for dev. In production, `NEXT_PUBLIC_API_URL` and the Keycloak URL silently fall back to localhost if unset. Fix: fail loudly in a production build when they are missing.

7. **[minor]** web/src/app/auth/callback/page.tsx, web/src/lib/api.ts, web/src/providers/auth-provider.tsx — rule 7.2: Arabic strings are hard-coded in code rather than in `ar.json`. This is inconsistent with `auth.*` keys added in the same PR. Fix: move them to i18n.

8. **[minor]** web/src/mocks/case-detail.test.ts (deleted) — rule 8.1: `buildCaseSteps` tests were removed and the replacement `buildSteps`/`timelineState` in `case-detail.tsx` has no tests. This covers the mapping of `state` and the "current step" rule. Fix: add a vitest for `timelineState` and `buildSteps`, including `upcoming`, `skipped` and `cancelled`. Also add tests for `buildQuery`, `errorMessage` and `apiFetch` 401/network handling.

9. **[nit]** web/src/app/tasks/task-inbox.tsx:end of file — a trailing blank line was added. `query.isError` there does not use the real message, unlike the other pages.

10. **[nit]** web/src/components/robot/robot-run-button.tsx — the doc comment is in Arabic (rule 7.2 says comments are English), and `ml-1` should be `ms-1` for RTL. `taskId` is declared but unused.

11. **[nit]** web/src/app/tasks/task-inbox.tsx — `t(\`assetKinds.${task.asset_kind}\`)` has no fallback, unlike the other pages. An unknown kind shows the raw key.

### Notes
- `openapi.json` and `api.d.ts` appear regenerated, and the types are taken from the contract. Good.
- Tokens are held in sessionStorage by `oidc-client-ts`, which is acceptable. Make sure the CSP and the Keycloak redirect URI allow-list cover `/auth/callback` and `/auth/silent-callback`.
- `use-agent-event-stream` and the robot runs still use mock data on the case detail page. The "demo" badge there should stay visible.
- I did not run the tests or lint, and I could not check AGENTS.md ownership boundaries.

## Round 3

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...1ee207bc721f on 2026-12-07 23:56._

### Verdict
`changes requested`

### Findings

1. **[major]** web/src/lib/api.ts:77 — rule security/auth: on any 401 the code calls `mgr.removeUser()` and dispatches `auth:unauthenticated` *before* checking anything else, and `getMe()` in `loadUser` also removes the user on 401. A single 401 from any endpoint (including a transient one or an endpoint that 401s for a non-session reason) signs the user out and drops the session. It also fires for requests made with no token. Fix: remove the user only when a token was actually sent. Try a silent renew and one retry first. Do not `await` or swallow the promise: `removeUser()` is async and is not awaited here.

2. **[major]** web/src/lib/oidc.ts:25 — rule security (token storage/renewal): `automaticSilentRenew: true` uses a hidden iframe against `/auth/silent-callback`, but the callback page is wrapped in `AuthProvider` and the sign-in gate. `AppShell` bypasses the gate for `/auth`, yet `AuthProvider` still runs `loadUser()` inside the iframe and the `onUserLoaded` handler. That calls `/me` from the iframe and can set `error` or trigger `removeUser`, which wipes the shared sessionStorage session. Fix: skip `AuthProvider` side effects on `/auth/*` routes (or render those routes outside the provider).

3. **[major]** web/src/app/tasks/task-inbox.tsx, web/src/providers/hybrid-data-provider.ts:131 — rule "never trust/fake server state": the "mark done" action mutates the in-memory mock (`Object.assign(row, variables)`) and shows the task as submitted without any server call. There is a demo notice, but the task state looks like a real submission to the user. The banner is the only guard and `update` silently succeeds. Fix: keep it, but make the demo state explicit on the action button/result. Alternatively disable the submit button until `/me/tasks` exists.

4. **[major]** web/src/providers/hybrid-data-provider.ts:70-74 — rule contract fidelity: `getList` for `cases` ignores `pagination` when `mode: "off"` and requests `limit=200`, while the board shows `result.total` as "total cases". When the real total exceeds 200, the kanban silently truncates and the count disagrees with the displayed cards. Fix: page through all results, or show "showing 200 of N". Also check the API's maximum `limit`; a value above it returns 422.

5. **[minor]** web/src/app/assets/page.tsx:48 — `kind` filter list is hard-coded and omits `maintenance_contract` and `cleaning_contract`, which `AssetKind` (and the old frontend) supported. Contract enum for `kind` lists only 5 values, so this matches the contract, but those assets can no longer be filtered or labelled. Fix: confirm with the backend that these kinds are still valid and keep `assetKinds.*` i18n for them.

6. **[minor]** web/src/lib/api.ts:49 — `buildQuery` drops `false` booleans? No: it keeps them, but drops `""` and `null`. The `expired` filter sends `true` only; fine. However, `limit`/`offset` of `0` are kept, which is correct. No action beyond adding unit tests: the new `api.ts`, `oidc.ts`, `hybrid-data-provider.ts` and `buildSteps` have no tests, and `case-detail.test.ts` was deleted without a replacement test for the new `buildSteps`/`timelineState` mapping. Fix: add vitest tests for `buildQuery`, `errorMessage`, `timelineState`/`buildSteps`, and the provider filter mapping.

7. **[minor]** web/src/components/robot/robot-run-button.tsx:1-50 — the file's comment and strings mix concerns: the `title` and visible label for a non-operator are the same text, and the demo `<p>` uses `mr-1` (physical, not RTL-safe) rather than `me-1`. Fix: use logical properties (`me-1`), and drop the redundant `title`.

8. **[minor]** web/src/app/tasks/task-inbox.tsx — the error branch still renders the generic `app.error` rather than `query.error?.message`, unlike the other screens. Fix: align with the other pages (`role="alert"` plus the message).

9. **[minor]** web/src/app/auth/callback/page.tsx:22 — hard-coded Arabic strings bypass i18n (also in `auth-provider.tsx`, `api.ts`). Fix: move them to `ar.json` and use `translate`.

10. **[nit]** web/src/lib/api.ts:81 — `Number(rawTotal)` on a malformed header gives `NaN`, handled; fine. But `readBody` falls back to returning raw text for non-JSON, so a 200 HTML response is cast to `T`. Fix: reject non-JSON on `ok` responses.

11. **[nit]** web/src/app/robots/page.tsx — `/robots` shows a demo panel with a permanently disabled button and unused i18n keys (`refresh`, `noDiagnostics`, `screenshots`). Fix: remove the unused keys.

### Notes
- The ordering fix for #1 and #2 is the priority, because together they can log users out in a loop (the silent-renew iframe sharing sessionStorage).
- I reviewed from the supplied diff only and did not open `AGENTS.md`, `docs/REVIEW_CHECKLIST.md` or `docs/DESIGN.md`, so the rule references above are by topic rather than by checklist section number. Please map them to the checklist before filing.
- The `web/` tree is owned by OpenCode per CLAUDE.md. Confirm this branch's authorship matches the ownership rules.
- `openapi.json` and `api.d.ts` appear consistent with the new endpoints. `api.d.ts` has no hand edits.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...2d94aa5bc817 on 2026-12-08 00:33._

### Verdict
owner approval

### Reason
Round 3 majors fixed (401 renew/retry, /auth routes, mock mark-done disabled, 200-case cap notice); AI and mimo rounds exhausted

### Approved commits
- 2d94aa5 fix: English doc comment and RTL-safe margin in robot run button
- 17521a3 fix: show "showing N of total" when the case board is capped at 200
- 3971942 fix: disable mark done on mock tasks until /me/tasks exists
- b98acbf fix: renew silently and retry once on 401, clear session only if a token was sent
- d4a76e3 fix: skip AuthProvider side effects on /auth routes

### Findings
None.
