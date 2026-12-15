# Review: docs/backend-api-rules-followup

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: gemini (gemini/gemini-3.8-flash; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached) - origin/main...9288f955dfaa on 2026-12-14 13:49._

### Verdict
approve

### Findings
None.

### Notes
- The changes consistently document the owner's 2026-12-14 decision on 3-PR expand–contract breaking API changes across skills, decisions, API contract, and review checklist.
- Ownership boundaries are strictly respected (only documentation and skill files under backend ownership modified).

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...b6f8a4b647ee on 2026-12-15 09:08._

### Verdict
`changes requested`

### Findings
1. **[major]** `reviews/docs-backend-api-rules-followup.md:9` — rule AGENTS.md "Review gate" / `docs/REVIEW_GATE.md` (pre-push/CI gate): the last round (gemini, round 1) reviewed `9288f955dfaa`, but the branch head `b6f8a4b` ("docs: the one exception to additive-only v1 …") changes files outside `reviews/` (`scripts/review_gate.py:133-140,179-189` counts *any* file outside `reviews/`, docs included). The gate will therefore refuse the push and CI's "Review gate" check will be red: the change under review is not covered by a review round. Fix: run the fix round now (`powershell -File scripts/review.ps1`, round 2 of 3), fix blocker/major, commit the file. Also check the merge `d4eea0d`: only its conflict resolutions count, but if it resolved a conflict in `.claude/skills/**` or `docs/**` it needs coverage too.

2. **[minor]** `.claude/skills/api-change/SKILL.md:21-27` — rule §6.1 (API contract): step 3 says the old shape is removed "after step 2 is merged" only, while the exception below (lines 30-34) requires *additionally* that "at least one release has passed since it was deprecated". The procedure contradicts its own exception, and someone following the three numbered steps can remove a field the day the web PR merges. Fix: add the one-release (and robot) conditions to step 3 so the list is complete on its own.

3. **[minor]** `.claude/skills/api-change/SKILL.md:32` — rule §6.1 + `docs/rpa/BALADY_ROBOT_CONTRACT.md` §0: "no caller is left … in the robots (robot contract, mock robot)" is presented as the whole robot condition, but any change to the robot's arguments must bump `ROBOT_CONTRACT_VERSION` in the same PR, and a deployed robot with the old argument set fails the run with `ROBOT_CONTRACT_MISMATCH` (the mock robot in the repo proves nothing about the UiPath package). Fix: name the `ROBOT_CONTRACT_VERSION` bump and the robot upgrade as part of the removal PR.

4. **[minor]** `docs/REVIEW_CHECKLIST.md:68-69` — rule §6.1: the checklist tells reviewers that "a breaking change is expand–contract in three PRs" but not that step 3 (the removal) is the one allowed exception nor how to verify its three conditions. As written, a reviewer reviewing a legitimate step-3 PR against this checklist must flag it as a breaking change. Fix: add one clause pointing at the removal conditions (deprecated in `openapi.json`, no caller in `web/` or the robots, one release passed) so the reviewer can accept it.

5. **[minor]** `AGENTS.md:112` — rule §6.1 / §10.5: "v1 is additive only (skill `api-change`)" is now the only always-loaded statement of the rule and it contradicts the skill it points to (which allows one removal). AGENTS.md overrides what conflicts, so an agent that reads only AGENTS.md will refuse the permitted step-3 removal. Fix: reword in place (no new line — the file is at the 120-line limit): "v1 is additive only, one expand–contract exception (skill `api-change`)".

6. **[nit]** `docs/API_CONTRACT_P2.md:22-25` — rule §6.1: "**The only removal v1 allows** … Nothing else is removed or changed in place" is immediately followed by the alias bullet that removes the old unversioned paths with the owner's approval. Scope the sentence to `/api/v1` shapes and cross-reference the alias bullet.

7. **[nit]** `.claude/skills/api-change/SKILL.md:17` and `docs/API_CONTRACT_P2.md:16` — rule §6.1: the bold is malformed — `**v1 is additive only** (one exception, below)**:**` renders a literal `**:**`, and the contract line runs to ~135 characters against the ~100-character wrap used in these docs. Fix: `**v1 is additive only** (one exception, see below):` with the line rewrapped.

8. **[nit]** `.claude/skills/api-change/SKILL.md:25,28`, `docs/REVIEW_CHECKLIST.md:69`, `docs/DECISIONS.md` (2026-12-14 row) — rule `docs/REVIEW_GATE.md` / skill `ci-and-ruleset`: the required check is named `Web (lint + build)` and the job names are required "character for character"; "the required 'Web' check" names a check that does not exist. Use the full name once per file.

9. **[nit]** `.claude/skills/web-commands/SKILL.md:12` — the inserted text leaves a dangling "Details:" on a line of its own followed by `web/README.md`; re-wrap the paragraph so the sentence reads continuously.

### Notes
- The substance of the owner decision is documented consistently across `docs/DECISIONS.md`, `docs/API_CONTRACT_P2.md`, the `api-change` skill and `docs/REVIEW_CHECKLIST.md` §6.1; the `docs/DEPENDENCIES.md` change (record in the PR body or the DECISIONS row) matches how `scripts/dependency_gate.py` reads the PR body, and `pnpm run --if-present gen:zod` matches the existing line in the `api-change` skill.
- Docs/tooling-only PR: §10.1 (`docs/features/<feature>.md`) and §10.3 (Claude security review) are N/A — say so with the reason in the PR body, and keep the "MCP verification" section with an N/A reason (§9.1).
- The DEPENDENCIES rule still has no recorded home for a comparison that ends in "no package chosen / recommendation declined"; consider "the PR body if there is one, otherwise the DECISIONS row" plus a note for the no-decision case.
- Branch name `docs/backend-api-rules-followup` and the `docs:` prefixes are correct; `AGENTS.md` ownership (`.claude/skills/`, `docs/`) is respected, and the merge of `origin/main` into the branch is fine — the owner merges the PR.
- Round 1 was gemini (non-Claude), which is the right reviewer for a docs/tooling PR; only the coverage problem in finding 1 needs fixing before the PR can be green.
