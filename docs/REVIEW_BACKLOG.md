# Review backlog

Owner, 2026-12-15 (management demo in ten days): a review round's `minor` and `nit` findings
are not fixed on the branch; they are listed here, one line each, and fixed after the demo.
A `blocker` or `major` is still fixed before the push. Remove a line in the PR that fixes it.

| PR | Finding | File |
|---|---|---|
| #91 | [minor] "web outputs are checked here until the stale-schema test lands" is stale: `generated.test.ts` checks the Zod output in the Web job | `docs/REVIEW_CHECKLIST.md` §6.1 |
| #91 | [nit] two lines still past the ~100-character wrap | `.claude/skills/api-change/SKILL.md`, `docs/API_CONTRACT_P2.md` |
| #91 | [nit] "once `web/` has `gen:zod`" is stale (`gen:zod` is on main) | `docs/CODE_RULES.md`, `.claude/skills/web-commands/SKILL.md`, `docs/REVIEW_CHECKLIST.md`, `docs/COMMANDS.md` |
| #91 | [nit] no record location for a comparison that ends with no package chosen | `docs/DEPENDENCIES.md` |
| #91 | [nit] the audit pointer sits inside the PowerShell block | `docs/COMMANDS.md` |
| #91 | [nit] names CodeRabbit, which `docs/REVIEW_GATE.md` does not list | `docs/DECISIONS.md` |
