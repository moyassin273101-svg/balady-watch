# Review: feat/web-zod

**Reviewed by:** round 1: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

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
