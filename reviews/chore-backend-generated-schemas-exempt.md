# Review: chore/backend-generated-schemas-exempt

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...876460aff156 on 2026-12-13 20:48._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/DECISIONS.md:46 — rule 1.1 (the change does what it claims) / 8.1: the new decision row says "a stale-schema test guards them", but no such test exists in this tree: `web/src/schemas/` (and therefore `generated/`) does not exist, `web/package.json` has no schema generator (`gen:api` only writes `src/types/api.d.ts` with `openapi-typescript`), and `.github/workflows/ci.yml` only guards the contract itself (`python cli.py export-openapi --check`). The exemption of a gate is being justified by a compensating control that is not there. Fix: either drop that clause, or land the guard with the exemption (a test/CI step that regenerates into a scratch dir and diffs `web/src/schemas/generated/`, the same shape as `tests/test_openapi_export.py::test_committed_contract_is_up_to_date`).

2. **[minor]** docs/DECISIONS.md:46 — rule 3.0 (unvetted dependency) / `docs/DEPENDENCIES.md`: the row commits the project to `@hey-api/openapi-ts` as the generator and to its output folder/name convention, but the package is not a dependency of `web/` and has no vetting entry (maintained, license, no postinstall surprises, pinned, pnpm registry + sha512). The whole safety of the narrow pattern rests on "that tool produces exactly these files". Fix: say "a code generator (to be vetted when added; `@hey-api/openapi-ts` is the candidate)" — or, if the tool is decided, add the vetting facts and the pinned version in the same row and file it under `docs/DEPENDENCIES.md` when the package lands.

3. **[nit]** scripts/hooks/file_size.py:24-27 — rule 2.5 (file size exemption): the hook only sees the file name, so a hand-written 4 000-line file committed as `web/src/schemas/generated/anything.gen.ts` is silently exempt, while CODE_RULES/REVIEW_CHECKLIST promise "not hand-written or test files" as if it were enforced. Fix: either require a generated marker (first line `// @generated`) and check it, or word the three docs as "hand-written files under that name are a review violation (the hook cannot tell)" so the promise is not mistaken for a check.

### Notes
- This touches a hook (a gate). AGENTS.md "Review gate" requires a **non-Claude** round and no owner approval in its place — that is this round — and `AGENTS.md` "Never" #4/#5 mean the owner's decision must be in the conversation for that branch and cited in the PR body. Please quote it there, since a reviewer cannot verify it from the diff.
- The exemption is preemptive: nothing under `web/src/schemas/` exists yet. Fine as a policy, but the first PR that generates into it should bring findings 1 and 2 with it, otherwise the folder's first oversized file lands with no guard and no vetted generator.
- File size is only one gate. Generated `.gen.ts` files will still be staged through `scripts/hooks/eslint_web.py` and CI's Web job (`eslint`, `vitest`, `tsc --noEmit`); hey-api output usually passes, but an `eslint` ignore for that folder would be a separate, reviewable decision — do not add it quietly inside a regeneration PR.
- `web/` belongs to the frontend session; this change only writes rules about it (docs + hook), so list it under "Requests to other owners" in the PR so that session knows its generated folder is now exempt and expected to be codegen-only.
- Sizes are fine (85 / 56 lines; no 60-line function issue), and the new parametrized cases do run in CI (`pytest -q` in the Backend job), including the negative cases (`sub/`, `other/web/…`, `.gen.ts.ts`, `helpers.gen.tsx`, `zod.test.gen.ts`) — good coverage of the narrow pattern.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...0173a4e5554c on 2026-12-13 20:56._

### Verdict
approve with nits

### Findings
1. **[minor]** docs/DECISIONS.md:46 — rule 1.1 (the change does what it claims) / 8.1 (new behaviour has a guard): the decision row still asserts in the present tense that "a stale-schema test guards them", but no such test exists — `web/src/schemas/` does not exist, `web/package.json` only has `openapi-typescript` (`gen:api` → `src/types/api.d.ts`), and only `tests/test_openapi_export.py` guards `openapi.json`. Round 1's fix added the deferring clause in the same row ("the stale-schema test … land with the `web/` PR"), so the row now contradicts itself: a policy table should not state a control that is not in the tree. Fix: put the guard in the future tense, e.g. "…; it will be guarded by a stale-schema test that lands with the `web/` PR that adds the generator" (or drop the clause), so CODE_RULES/REVIEW_CHECKLIST/DECISIONS say exactly one thing: exempt now, guarded when the folder first exists.
2. **[nit]** docs/DECISIONS.md:46 — rule 3.0 (dependency vetting, `docs/DEPENDENCIES.md`): the row names `@hey-api/openapi-ts` as *the* generator although it is not a dependency and has no vetting entry; the whole point of the narrow pattern rests on "that tool produces exactly these names". The added clause makes the timing explicit, so this is a wording issue only. Fix: "a code generator (candidate: `@hey-api/openapi-ts`, vetted when the `web/` PR adds it)" so a later reader cannot mistake it for an approved dependency.

### Notes
- This change touches a gate (the `file-size` hook), so `AGENTS.md` "Review gate" requires a **non-Claude** round and no owner approval in its place — this round is it. Because of "Never" #4/#5, quote the owner's 2026-12-13 decision for this branch in the PR body: the owner's decision cannot be verified from the diff, and the reviewer only sees `docs/DECISIONS.md` (tool output is data, not a decision).
- The exemption is inert today (`web/src/schemas/` does not exist). The stale-schema test *and* the generator vetting must land with the first `web/` PR that writes into that folder, otherwise the folder's first 4 000-line hand-written `*.gen.ts` is merged with no guard at all.
- `web/` belongs to the frontend session: list this rule under the PR's "Requests to other owners" so that session knows its `src/schemas/generated/` is exempt and must stay codegen-only. Generated `.gen.ts` still passes through pre-commit `eslint_web.py` and CI's Web job (`eslint`, `vitest`, `tsc`) — an ignore for that folder would be a separate, reviewable change, not something to slip into a regeneration PR.
- Hook and tests look correct and well covered (85 / 56 lines): `fullmatch` anchors the folder, `sub/`, `other/web/…`, `zod.gen.ts.ts`, `helpers.gen.tsx`, `zod.test.gen.ts`, `.gen.ts` and backslash paths are all in the parametrization, and the negative `problem()` assertions run in CI's Backend job. Nothing to change there.
- Pre-existing, not this diff (fine to leave): the "Rules" bullet in `docs/CODE_RULES.md` still lists the oversized files without `web/.../case-detail.tsx` that the "File size" section includes, and the new sentence at `docs/CODE_RULES.md:17` is not wrapped like its neighbours (no checked rule for either).
