# Review: feat/web-zod

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...904a11c7d14a on 2026-12-13 20:20._

### Verdict
changes requested

### Findings
1. **[major]** scripts/hooks/file_size.py:22 — rule 2.4: Files changed are outside the frontend author's ownership area (`AGENTS.md` "Team and ownership"). The branch `feat/web-zod` modifies backend-owned files (`scripts/hooks/file_size.py`, `tests/test_file_size_hook.py`, `docs/CODE_RULES.md`, and `docs/DEPENDENCIES.md`). Frontend owns `web/` and `web/`'s sections of `docs/features/` only. Fix: Request the backend owner to commit the `file_size.py` exemption and related rule updates on `main`, or split those commits into a backend PR (`chore/backend-file-size-zod-exemption`) before merging this frontend PR.
2. **[nit]** web/src/lib/api.ts:132 — rule 1.1: If `known.route.body` is defined on a route but `init?.body` is omitted (`undefined`), the condition `typeof init?.body === "string"` skips client-side validation instead of validating whether the schema allows an absent body. Fix: Check `!known.route.body.safeParse(typeof init?.body === "string" ? readJson(init.body) : undefined).success`.

### Notes
- Client validation and contract matching are well-tested across edge cases, and console logging on mismatch properly strips sensitive keys and values.
- Dependency overrides in `pnpm-workspace.yaml` cleanly mitigate known transitive CVEs in `@hey-api/openapi-ts`.
- Modern Standard Arabic copy in `ar.json` and client error messages conforms to Saudi enterprise standards without colloquialisms.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...17c32c112301 on 2026-12-13 20:33._

### Verdict
`changes requested`

### Findings

1. **[major]** `scripts/hooks/file_size.py:19-23` (with `tests/test_file_size_hook.py:21-28`, `docs/CODE_RULES.md:73-75`, `docs/DEPENDENCIES.md:47-49`) — rule 2.4 (`AGENTS.md` ownership), and `AGENTS.md` "Review gate" / "Never" 5 (a hook, i.e. a gate, is relaxed). A frontend-session branch edits four files outside `web/`: the pre-commit hook, its test, and two `docs/` pages (one of them adds an owner rule). The hook change removes the file-size limit for `web/src/schemas/generated/*.gen.ts`, and both the code comment and `CODE_RULES.md` rest on an "owner decision 2026-12-13" that a reviewer cannot verify from the diff. The exemption itself is narrow and well guarded (`generated.test.ts:31` fails if the folder holds a file the generator did not write), so the objection is procedural, not technical: a gate must not be loosened on an unverified claim, and the files belong to the backend session. Fix: have the owner confirm the decision in the PR/branch conversation and record it where a reviewer can see it (PR body or `docs/DECISIONS.md`), or move these four files to a backend/tooling branch and ask for them under "Requests to other owners"; a comment inside the hook is not evidence for a reviewer.

2. **[minor]** `docs/REVIEW_CHECKLIST.md:23-27` — rule 2.5 (file size, the rule reviewers apply). The diff adds the `web/src/schemas/generated/*.gen.ts` exemption to `docs/CODE_RULES.md` and to the hook but not to the checklist's own exemption list, so the three now disagree: a reviewer following §2.5 still has to reject the new 1361-line `zod.gen.ts` (and `case-detail.tsx`-style digests of the rule drift). Fix: update §2.5's exempt list (and note that `forms.ts` in that folder keeps the limit) in the same PR that changes the rule.

3. **[minor]** `web/src/schemas/forms.ts:69` with `web/src/lib/robot-form.ts:79` — rule 1.1 (edge cases). `chosen()` runs `z.string().min(1, …)` *before* the `.pipe()`, so a `step_key`/`account_key` of only spaces passes the form check; `buildCreateBody` then trims `key`, `display_name_ar`, `process_name` and `account_key` but sends `step_key` untrimmed, so the whitespace value goes to the API and comes back as a server 422 instead of the field message the form promises (`docs/features/web-validation.md` §5). Fix: `z.string().trim().min(1, "validation.required").pipe(field)` and trim `step_key` in `buildCreateBody` like its siblings.

4. **[minor]** `web/src/lib/human-tasks.ts:113` — rules 7.2 (Arabic user-facing text) and 1.2 (clear failures). `evidenceUpload.parse(...)` throws a `ZodError`, not an `ApiError`; `use-task-submit.ts:53` shows `cause.message`, which is Zod's English text, in an otherwise Arabic UI, and every other caller in this module fails with `ApiError` (so a status-based branch like `linkErrorKey`/`sendHeartbeat` would misread it as status 0 "server down"). Fix: `safeParse` and `throw new ApiError(422, INVALID_INPUT_MESSAGE)` (or return the issue key) as `apiFetch` does for bodies.

5. **[nit]** `web/src/lib/contract-log.ts:4,10-14` with `docs/features/web-validation.md:26-27` — rule 1.1 (the change does what it claims). `FIELD_NAME = /^[a-z][a-z0-9_]{0,39}$/` also matches a plain lowercase word, so a key the server chose in a map (e.g. `chrome`, `abc`) would be logged verbatim, while the JSDoc and the feature doc state that such a key is always logged as a placeholder. No listed schema currently produces a path into a `z.record` key, so nothing leaks today; the guarantee as written is just stronger than the code. Fix: narrow the sentence ("a path part that is not snake_case …"), or reject map positions explicitly (e.g. keep `{}` for path parts reached through a `record`).

6. **[nit]** `web/README.md:6-21` — rule 2.4 is not at stake here, but the tooling contract is: `@hey-api/openapi-ts@0.99.0` (`web/node_modules/@hey-api/openapi-ts/package.json:116-118`) declares `engines.node >= 22.18.0`, and the generator now runs inside `pnpm test` (`generated.test.ts:19`), yet the README only says "Node.js 22 and 24". A developer on Node 22.0–22.17 gets a confusing failure in tests and `gen:zod` (pnpm does not enforce `engines`), while CI's `node-version: "22"` (`.github/workflows/ci.yml:269`) resolves to the latest 22.x and passes. Fix: state the minimum (`Node >= 22.18`) in the README's first paragraph.

### Notes
- I checked the new route guard against every caller I could read: `/me`, `/me/tasks`, `/assets`, `/branches`, `/dashboard/summary`, `/cases`, `/cases/{id}` (+ `agent-steps`, `robot-runs`), `/documents`, task complete/decide/robot-run, `/task-links/resolve`, robot-runs launch/cancel/heartbeat, `/robots/diagnostics`, and the admin definitions/steps/audit-log/users/roles routes all map to a `ROUTES` entry; `/robot-runs/{id}/abandon` (`sendBeacon`) and `/cases/{id}/events/stream` (raw `fetch`) correctly bypass `apiFetch`, and `findRoute` strips the query so `useCustom` URLs (`use-case-live.ts:41`) still match.
- The `include`-on-write check is consistent with the rest: `zTaskComplete`/`zTaskDecide` are `nullish`, so `{note: null}` from `completeTask`/`decideTask` still passes; the 401 renew path re-runs `checked()` on the retried answer, and a mismatch surfaces as `ApiError(status=200)` so `lib/query-retry.ts` does not retry a contract error.
- The 3.0 rule-11 trail is fine in the diff (zod pinned, generator pinned, `overrides` in `pnpm-workspace.yaml` are not registry names), but the `## New dependency` section with the vetting checklist is PR-level and I cannot see it here — neither can I see "MCP verification" (§9.1), "Security review (Claude)" (§10.3) or `reviews/feat/web-zod.md`; the gate needs all four before a push.
- Per `AGENTS.md` "Review gate", this branch touches a security control (the pre-commit hook), so it needs a non-Claude round (this one) *and* must not be carried by an owner approval instead; the same round must not be the second of a pair of fix rounds that leaves a `major` open.
- Nice touch worth keeping: `generated.test.ts` compares the committed file *and* the folder listing, which is what makes the hook exemption reviewable rather than a blank cheque.

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...12d5a5bd1d4c on 2026-12-14 09:17._

### Verdict
approve with nits

### Findings
1. **[minor]** `web/src/lib/task-links.ts:55` — rule 1.2: an email link whose `token` is longer than 200 characters is only caught by `apiFetch`'s generic body check (`web/src/lib/api.ts:134-137`), so the page shows `taskLink.failed` («تعذّر فتح المهمة من الرابط. حاول مرة أخرى.») — a "try again" message that can never help, because `linkErrorKey` sends 422 to its `default`. The schema written and tested for exactly this case, `taskLinkForm` (`web/src/schemas/forms.ts:42`, `web/src/schemas/forms.test.ts:57-61`), is never called, while `docs/features/web-validation.md:37` presents it as a check the link page performs ("token 1 to 200 characters → the link's error message") and the empty-token case one line above does produce a specific key (`taskLink.missing`). Fix: in `openTaskLink`, validate `{ token }` with `taskLinkForm` before resolving and return a specific key (a `taskLink.invalid`/`validation.tooLong` message), as the `token === ""` branch already does; the call stays off the wire either way.

2. **[nit]** `web/src/lib/api.ts:134` — rule 1.1: the guard `known.route.body && (sent === undefined || typeof sent === "string")` skips the contract check for every non-string body, not only `FormData` as the comment and `docs/features/web-validation.md:20-22` ("checks both") say. A caller that hands a plain object (no `JSON.stringify`), `URLSearchParams` or a `Blob` to a route that has a body schema gets it sent unchecked; no current caller does this (`jsonBody` always returns a string, `POST /documents` has no body schema). Fix: skip only `FormData` — `if (known.route.body && !(sent instanceof FormData))` and refuse when `sent` is not a string.

3. **[nit]** `web/src/lib/contract-log.ts:4` — rule 10.2: `FIELD_NAME` accepts any lowercase snake_case path part as a field name, so a map key that happens to be a plain lowercase word is logged verbatim (the comment on lines 9-11 admits it), while `docs/features/web-validation.md:25-27` (and §7 "No value … is logged") states "never a value"; the test at `api-contract.test.ts:104` only covers an email key, which is rejected by the pattern. Fix: either log only paths that resolve to a known field of the schema, or state the exception in §4 of the handoff file.

### Notes
- I cannot see the PR body in this diff: it must carry the `## New dependency` checklist line for `zod` 4.6.7 and `@hey-api/openapi-ts` 0.99.0 (`docs/DEPENDENCIES.md`, enforced by `scripts/dependency_gate.py` — checklist 3.0), the "Security review (Claude, extra layer)" section (10.3) and "MCP verification" evidence (9.1). Unverified here, not a finding.
- `generated.test.ts` runs `@hey-api/openapi-ts` inside the test suite and `web/README.md` requires Node ≥22.18, but `web/package.json` has no `engines` field. There is no `.github/workflows` in this worktree, so please confirm the CI `web` job runs ≥22.18; adding `engines` would fail locally with a clear message instead of a generator error.
- `MAX_SEARCH_LENGTH = 100` (`web/src/schemas/forms.ts:102`) duplicates the max of the generated `assetSearch` right below it, which slightly contradicts the file header's "One source for the limits"; `forms.test.ts:147` keeps them in step, so it is guarded — deriving the number from `assetSearch` would remove the duplicate.
- Verified in the diff and covered by `api-contract.test.ts`: an unlisted route is refused before anything is sent, a body that does not fit gives 422 + `INVALID_INPUT_MESSAGE`, an answer that does not fit gives `CONTRACT_MESSAGE` with the answer's own status, unknown fields are dropped, and `response: null` routes return `null` (the 204 case).
- I opened `docs/features/web-validation/03-task-reason-required.png` (matches §5/§9); the other five screenshots are binary and could not be checked beyond their names, which agree with the §9 browser-check list.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...22b33ae62fcf on 2026-12-14 11:52._

### Verdict
owner approval

### Reason
Two merges of main (after #84 and #87) and regenerated files only (pnpm run gen:api, pnpm run gen:zod); no hand-written change since round 3

### Approved commits
- 22b33ae chore(web): regenerate API types and Zod schemas from openapi.json after #87 (Excel import)
- 8f183cd Merge remote-tracking branch 'origin/main' into feat/web-zod
- bdf2b33 chore(web): regenerate API types and Zod schemas from openapi.json after #84 (license intake)
- 853486a Merge remote-tracking branch 'origin/main' into feat/web-zod

### Findings
None.
