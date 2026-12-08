# Review: feat/web-cleanup

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5); round 3: gemini (gemini/gemini-3.5-flash-lite); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...4c7502837441 on 2026-12-08 09:44._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/app/page.tsx:5 — rule 7.5 (one logical change per commit; the PR is titled "split large components"): `export const instant = false;` is a behaviour/config change unrelated to the refactor. Fix: move it to its own `fix:`/`chore:` commit, or say in the commit body why it is needed. It matches the existing use in `cases/[id]/page.tsx`, so the export itself is not the problem.
2. **[minor]** web/src/app/assets/page.tsx:~75 — rule 1.1 (the change does what it claims): `AssetHeader` now always renders "N total". Before, it showed only when `query.isSuccess`. During loading or on error the header now says "0 total", which is wrong. Fix: pass `showTotal={query.isSuccess}` to `AssetHeader`, or render the count only when it is known.
3. **[minor]** web/src/app/assets/page.tsx:1-12 and web/src/app/dashboard/page.tsx:1-8 — rule 7.5: the diff also reorders imports (the `@refinedev/core` import moves, a blank line is dropped, the `useMemo` import is removed). Because the import order changed, the `PAGE_SIZE, KINDS, …` import now sits after the `@/…` imports. Fix: restore the previous import grouping to keep the diff focused.
4. **[nit]** web/src/app/assets/page.tsx:~285 — rule 7.1: `AssetError({ query: { error: unknown } })` plus the `as { message?: string }` cast throws away the typed error that `query.error?.message` gave before. Fix: take `error: Error | null` (or `{ message?: string } | null`) as the prop, without a cast.
5. **[nit]** web/src/app/assets/page.tsx:~12-60 — rule 2.5: the file is now exactly 300 lines, so any later edit will break the limit. `AssetFilters` takes 10 props and is also close to the 60-line function limit. Fix: pass one `{ state, setters }` object, or move the `Asset*` select components into `assets/filter-controls.tsx`.
6. **[nit]** web/src/components/layout/app-shell.tsx:59 — rule 7.1: `onLogin: () => void` is called as `void onLogin()`, but `login` is async in the auth provider. Fix: type it `() => void | Promise<void>` so the intent is visible. The same applies to `onLogout`.
7. **[nit]** web/src/components/layout/app-shell.tsx:14 — the JSDoc ("sidebar on the start side… renders outside the Refine context") and the comment explaining why `/auth` skips the sign-in gate were deleted. Fix: restore both. They record non-obvious behaviour.
8. **[nit]** web/src/app/assets/page.tsx — `useMemo` was removed from `buildFilters`, so `useList` now receives a new `filters` array on every render. Refine hashes the query key, so this should not trigger extra fetches. Fix: confirm that, or keep the memo.

### Notes
- I did not run eslint, tsc or a build, so the line and function limits are checked by reading the diff only. Run the `file-size` hook before pushing.
- The extraction of `filters.ts` and the `KpiCard` split look behaviour-preserving.
- This branch is OpenCode's (`feat/web-*`), so the review chain is `claude -p` and then mimo. The record belongs in `reviews/feat-web-cleanup.md`.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...8c0ae87b841c on 2026-12-08 10:23._

### Verdict
`changes requested`

### Findings
1. **[major]** web/src/app/assets/filter-controls.tsx:35-43 — rule: no behavior change in a refactor. The old page reset to page 1 in the `onChange` of the branch, kind and expiry selects. The new `AssetFilters` calls `setPage(1)` only for the branch select. `AssetKindSelect` and `AssetExpirySelect` now pass `actions.setKind` and `actions.setExpiry` straight through. A user on page 3 who changes the kind or expiry filter keeps `page=3` against a smaller result set. That shows an empty table or "no assets" with no way back except Prev. Fix: wrap `setKind` and `setExpiry` the way `setBranch` is wrapped, or reset the page in one place, for example `setFilter(setter)` or an effect on `[branch, kind, expiry]`.
2. **[minor]** web/src/app/page.tsx:5 — rule: scope and unverified API. `export const instant = false;` is an unrelated change in a PR whose subject is splitting components. I could not confirm that `instant` is a valid Next route-segment export. My Grep of `web/` for `"next":` and `instant` returned no matches, so I have not seen the Next version. A bare `instant` export is not a documented segment config that I know of. At best it does nothing, and at worst it fails the build or validation in the Next version in use. Fix: say which Next version and which validation requires this, or drop the change from this PR.
3. **[nit]** web/src/app/dashboard/page.tsx:3-8 — the import reorder moves `@refinedev/core` below `next/link` with no functional reason. It is churn and may conflict with the project's import-order convention. Fix: revert the reorder.
4. **[nit]** web/src/app/assets/page.tsx — the `AssetsPage` JSX builds `filters={{ branch, kind, expiry, searchInput }}` and `actions={{...}}` as inline literals spread over many lines. This gives the child new object identities on every render and adds nothing. Fix: pass the values in compact form or keep the prop shapes flat.

### Notes
- The file-size and function-length limits are met. `assets/page.tsx` is about 173 lines, `app-shell.tsx` about 181, and the new components are all under 60 lines.
- The `AppShell` change from `user?.permissions ?? []` to `user.permissions` is safe because the early return already narrows `user`.
- I did not open `docs/REVIEW_CHECKLIST.md`. The rule references above come from the diff and CLAUDE.md, not from the checklist's own numbering.
- No tests cover the page-reset behavior. A small test for finding 1 would stop it regressing.

## Round 3

_Reviewer: gemini (gemini/gemini-3.5-flash-lite) - origin/main...451c8e0bfcf2 on 2026-12-08 12:15._

### Verdict
approve

### Findings
None.

### Notes
- The PR cleanly extracts components to respect the file-size rule (functions ≤ 60 lines, file size limits).
- Frontend changes (`web/`) fall under OpenCode's ownership as specified in `AGENTS.md`.
- Imports and filtering logic have been cleanly refactored without breaking existing behavior.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...983486e45e28 on 2026-12-08 12:44._

### Verdict
owner approval

### Reason
Merge origin/main into feat/web-cleanup 983486e: app-shell conflict resolved (keep #25 split + #28 nav exact flag); checks pass; reviewed by owner

### Approved commits
- 983486e Merge remote-tracking branch 'origin/main' into feat/web-cleanup

### Findings
None.
