# Review: docs/backend-api-change-web-types

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...89bb62a33317 on 2026-12-14 10:25._

### Verdict
`approve with nits`

### Findings

1. **[minor]** `AGENTS.md:113-114` — rule 1.1: the always-loaded rule makes it mandatory that "the same PR regenerates `web/src/types/api.d.ts` and `web/src/schemas/generated/*.gen.ts` (`pnpm run gen:api`, `gen:zod`)", but neither half exists on this tree: `web/package.json:6-14` has `gen:api` only (no `gen:zod`, no `@hey-api/openapi-ts`), and `web/src/schemas/` does not exist at all. `docs/DECISIONS.md:46` (2026-12-13) says explicitly "Nothing is generated into that folder yet … land with the `web/` PR that adds them". AGENTS.md has precedence over the skill that carries the escape hatch (`.claude/skills/api-change/SKILL.md:57-59`), so a backend agent adding an endpoint today faces an unsatisfiable rule and could satisfy it by hand-writing a `*.gen.ts` — which `docs/REVIEW_CHECKLIST.md:23-26` and `scripts/hooks/file_size.py` treat as a violation/size-hook bypass. Fix: qualify the sentence the same way the skill does ("until `web/` ships `gen:zod`, regenerate `api.d.ts` and state the missing script in the PR"), or land this wording after that PR. The same unconditional phrasing should be qualified in `docs/DECISIONS.md:48`.

2. **[minor]** `docs/REVIEW_CHECKLIST.md:64` (and `.github/pull_request_template.md:21-24`) — rule 6.1: the new mandatory step has no reviewer rule and no PR box. §6.1 still says only "Any API change regenerates `openapi.json` … in the same PR", and the template's "API contract" section offers "API changed and `openapi.json` regenerated" only. Since there is also no stale-schema test yet (DECISIONS 2026-12-13 defers it to the `web/` PR), a backend PR that changes `openapi.json` and skips the two regenerated outputs passes CI (`ci.yml:70-71` only checks `openapi.json`) and the review gate silently — the rule exists only in a skill nobody is obliged to follow on review. Fix: add the two outputs to §6.1 and to the "API contract" box in the template, and name what enforces it (the stale-schema test once `web/` lands it).

3. **[minor]** `docs/DEPENDENCIES.md:27` — rule 3.0 (rule 11, unvetted dependency): "`pnpm audit` for a `web/` package … for the exact version that would be pinned" does not do that — `pnpm audit` audits `pnpm-lock.yaml` as installed, so a candidate that is not yet in the lockfile is never audited by the command given; the author would report a green audit of the wrong thing, and a comparison would look vetted when it was not. Fix: spell out an executable recipe (`pnpm add <pkg>@<version> --lockfile-only` then `pnpm audit`, or the advisory page/OSV for that exact version) and say where the output is recorded ("written next to the comparison" is unspecified).

4. **[nit]** `docs/DECISIONS.md:48` — rule 7.5 (one logical change per commit): the new row and the single commit bundle two unrelated decisions — regenerating the web outputs, and auditing dependency comparisons — so a later reader cannot cite one without the other, and the commit cannot be reverted or bisected cleanly. It also omits the branch name that the rows above it carry (`docs/backend-api-change-web-types`). Fix: split into two rows/commits (or at least two sentences with their own rationale) and add the branch name.

5. **[nit]** `CLAUDE.md:29` and `.claude/skills/api-change/SKILL.md:3` — rule 1.1: the layout line still says "backend: generated API types only" and the skill's frontmatter `description` still ends at "regenerating `openapi.json` in the same PR", while the diff gives the backend `web/src/types/api.d.ts` **and** `web/src/schemas/generated/*.gen.ts`. The two files a future agent loads first don't describe the new scope. Fix: "generated API outputs (`api.d.ts`, Zod schemas) only", and add "and the generated web types/schemas" to the skill description (and the `CLAUDE.md:86` index cell).

### Notes
- `AGENTS.md` is now exactly at the 120-line limit (`tests/test_instruction_files.py` / `scripts/instruction_files.py`), so this content cannot grow further; the rule text is already in the `api-change` skill, so consider trimming rather than adding next time.
- `web/package.json` pins pnpm through `packageManager` and the CI Web job installs with `--frozen-lockfile`, so regeneration from the backend tree is reproducible — good.
- Note the precedence wrinkle behind finding 1: `web/AGENTS.md` says the root `AGENTS.md` wins, so the skill's caveat does not override AGENTS.md.
- Merge-order risk worth a line in the skill: both the backend and the `balady-watch-web/` frontend worktree can touch `web/src/types/api.d.ts`; regenerate on a branch rebased on the latest `main` (or after the frontend's `web/` PR merges) or the second merge silently reintroduces stale types — nothing in CI compares `api.d.ts` to `openapi.json` today.
- Good: nothing weakens a gate — the file-size exemption and `.gen.ts` naming rule are untouched, and no hook, workflow or required check is relaxed.
