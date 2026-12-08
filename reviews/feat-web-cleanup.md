# Review: feat/web-cleanup

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
