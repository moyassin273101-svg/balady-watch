# Review: docs/backend-api-change-web-types

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free); round 3: opencode (opencode/deepseek-v4.1-flash-free); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 4:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...97320be8666c on 2026-12-14 10:32._

### Verdict
`approve with nits`

### Findings
1. **[minor]** `docs/LAYOUT.md:173-174` — rule 6.1 (and 1.1): the "full map" still says `web/` is "owned by the frontend Claude Code session; the backend session does not edit it", while this diff gives the backend the two generated outputs in `AGENTS.md:12,112-114` and `CLAUDE.md:29` — and `CLAUDE.md` points at `docs/LAYOUT.md` as the full version of exactly that line. A reader who follows the pointer finds the old, absolute rule. Fix: change the `web/` line to "owned by the frontend session; the backend edits only the generated API outputs (`src/types/api.d.ts`, `src/schemas/generated/*.gen.ts`)" in the same PR.
2. **[minor]** `docs/CODE_RULES.md:49` — rule 6.1: the code-rules list still reads "Any API change regenerates `openapi.json` in the same PR (CI checks it)". That file is one of the three `repo_context_files` PR-Agent is given (`.pr_agent.toml:7`) and is named by `docs/REVIEW_CHECKLIST.md:4` as a source of the rules, so every automated reviewer now sees the pre-change rule while the human-facing ones carry the new one. Fix: extend line 49 the same way §6.1 was extended ("…and, when `openapi.json` changed, `web/src/types/api.d.ts` (+ `*.gen.ts` once `web/` ships `gen:zod`); no other `web/` file").
3. **[nit]** `AGENTS.md:112-114` — rule 6.1: the always-loaded text still states unconditionally that the PR regenerates *both* `web/src/types/api.d.ts` and `web/src/schemas/generated/*.gen.ts`, but `web/package.json:6-14` has `gen:api` only and `web/src/schemas/` does not exist (`docs/DECISIONS.md:46`, 2026-12-13: "Nothing is generated into that folder yet"). The escape hatch lives only in the skill, the checklist and the template; round 1 asked for it here too, and `AGENTS.md` wins over the skill. Fix: "(the `gen:*` scripts `web/` has on `main`: `gen:api` today, `gen:zod` once its PR lands)".
4. **[nit]** `.claude/skills/api-change/SKILL.md:52` — rule 6.1: the sequence `…; pnpm run gen:api; pnpm run gen:zod` ends on a failing command on today's tree (no `gen:zod` script), which an agent may read as "regeneration failed" and then work around. Fix: `pnpm run --if-present gen:zod` (the form `ci.yml:290` already uses) and keep the sentence that says so.

### Notes
- `AGENTS.md` is at exactly 120 lines after this change (limit in `tests/test_instruction_files.py`); there is no room for another line, so the next edit has to trim something. Round 1 flagged the same.
- Round-1 finding on `.claude/skills/api-change/SKILL.md`'s description, `CLAUDE.md`'s layout line, the PR box and §6.1 are all addressed; the dependency-audit recipe in `docs/DEPENDENCIES.md:24-35` now gives a command that actually audits an uninstalled candidate.
- `docs/DECISIONS.md:48` still puts the two owner decisions (web outputs, dependency audit) in one row and one commit — round-1 nit 4 was only partly taken (branch name added). Acceptable, but a later reader cannot cite one without the other.
- `docs/REVIEW_CHECKLIST.md:67` ("CI checks `openapi.json` only") is accurate: `ci.yml` has no web-output staleness check, so this rule rests on review until the stale-schema test lands.
- Nothing here weakens a gate, a hook, a workflow or the file-size exemption; `test_every_path_the_instruction_files_and_skills_name_exists` still passes for the new paths (`web/src/types/api.d.ts` and `web/package.json` exist; the glob is not matched by its regex).

## Round 3

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...6593de55b9c8 on 2026-12-14 10:37._

### Verdict
`approve with nits`

### Findings

1. **[minor]** `.claude/skills/web-commands/SKILL.md:8-9` — rule 6.1 (and 2.4): the skill that the backend session loads for anything in `web/` still says "`web/` is owned by the frontend Claude Code session … The backend session does not edit it; it asks under 'Requests to other owners'", which now contradicts `AGENTS.md:12,112-114`, `CLAUDE.md:29`, `docs/LAYOUT.md:173-175` and the new bullet in the `api-change` skill. This is the same class of staleness rounds 1 and 2 fixed in `docs/LAYOUT.md` and `docs/CODE_RULES.md`, and it is the worst place to leave it: the rule requires the backend to run `pnpm` inside `web/` (exactly this skill's job), so an agent that opens it first is told the opposite. Fix: "the backend edits only the generated API outputs (`src/types/api.d.ts`, and `src/schemas/generated/*.gen.ts` once `gen:zod` lands); anything else is requested under 'Requests to other owners'", and add `gen:zod` / the candidate-audit commands to its command block.

2. **[minor]** `.claude/skills/api-change/SKILL.md:54-60` — rule 6.1: the new mandatory step can leave a backend PR permanently un-greenable, and the skill has no procedure for it. `Web (lint + build)` is a required check (`ci.yml:20,254-305`: install, lint, test, build, typecheck over `web/`), and once the regenerated `api.d.ts` is committed by the backend a type-breaking change fails `pnpm run typecheck`/`build` — yet the same bullet forbids the backend from touching a screen or a hand-written schema, and only says "say so under 'Requests to other owners'". "Say so" does not make the required check green (`docs/REVIEW_GATE.md:143`: the owner does not merge a red check). Fix: name the order explicitly — an additive v1 change keeps the build green and lands alone; a change whose types break `web/` lands after (or together with) the frontend's fix, and the owner decides if that means the types are regenerated in the backend PR only after the frontend PR merged.

3. **[minor]** `docs/DEPENDENCIES.md:34-35` — rule 11 (3.0): the new rule accepts "the message that makes the recommendation" as the only record of the audit commands and their results. That evidence never reaches the repository or the PR body, so `docs/REVIEW_CHECKLIST.md` §3.0 (whose only hook is "an unvetted dependency (`docs/DEPENDENCIES.md`)") and `scripts/dependency_gate.py` (which parses the PR body only) cannot see it, and nobody can re-check later which version was audited against what. Fix: require the commands and a one-line result in the PR body (its `## New dependency` section, or a line in the `docs/DECISIONS.md` row); keep the conversation message as an extra, not as the place of record.

4. **[nit]** `docs/REVIEW_CHECKLIST.md:65-66` — rule 6.1: the inline code span is broken across the line, so CommonMark renders it as `web/src/schemas/generated/ *.gen.ts` (with a space) — a path that does not exist — and it can neither be copied nor grepped. Fix: keep `web/src/schemas/generated/*.gen.ts` on one line.

5. **[nit]** `docs/COMMANDS.md:49-65` — rule 6.1: that file calls itself "Every command of the project" and its Web section already owns `pnpm run gen:api` and `pnpm audit`, but the two commands this diff makes routine are missing: `pnpm run --if-present gen:zod` (or "`gen:zod` once `web/` has it") and the candidate audit (`pnpm add <pkg>@<version> --lockfile-only` in a scratch copy, then `pnpm audit`; `pip-audit -r` for Python). Fix: add them there, or make the section point at skills `api-change` / `adding-a-dependency`.

### Notes
- `AGENTS.md` stays at exactly 120/120 lines (`scripts/instruction_files.py`), so nothing more can be added there; the next edit to that file must trim. The reflow in "Locked decisions and environment" ("the full list" → "full list") is churn without a line saved — harmless, but it makes the always-loaded file's diff noisier than needed.
- Round-1 and round-2 findings are addressed in this head: the conditional `gen:zod` wording in `AGENTS.md`, `docs/LAYOUT.md`, `docs/CODE_RULES.md`, §6.1, the PR box, the `--if-present` form, the executable candidate-audit recipe, and the skill description.
- Checked and fine: the new backticked paths still satisfy `tests/test_instruction_files.py::test_every_path_the_instruction_files_and_skills_call_exists` (`web/src/types/api.d.ts` and `web/package.json` exist; the `*.gen.ts` glob is not matched by its regex); the new skill `description` is 264 characters, one line, no `": "`; the `docs/DECISIONS.md` row is dated 2026-12-14, newest-last, and carries the real branch name (`reviews/docs-backend-api-change-web-types.md`); `web/package.json` has `packageManager: pnpm@12.27.0`, so `pnpm_gate` still passes and `--if-present` is available.
- Nothing weakens a gate: the file-size exemption, the `*.gen.ts` naming rule, the hooks, the workflows and the 7 required checks are untouched; the "CI checks `openapi.json` only" sentence is about the staleness check and is accurate (round 2, note 5).
- The rule now lives in eight places (`AGENTS.md`, `CLAUDE.md`, `docs/CODE_RULES.md`, `docs/LAYOUT.md`, `docs/REVIEW_CHECKLIST.md`, the `api-change` skill, the PR template, `docs/DECISIONS.md`) with three different formulations of the `gen:zod` condition ("once `web/` has it on `main`", "once `web/` has `gen:zod`", "where it exists"); they will drift the day that PR lands — worth one canonical sentence in the skill that the others point at.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...5991f4136523 on 2026-12-14 11:54._

### Verdict
owner approval

### Reason
docs-only merge of main into the branch (DECISIONS.md conflict, both rows kept); 3 AI rounds used

### Approved commits
- 5991f41 Merge remote-tracking branch 'origin/main' into docs/backend-api-change-web-types

### Findings
None.
