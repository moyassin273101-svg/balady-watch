# Review: fix/web-pending-items

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5) - origin/main...ac56cb01a689 on 2026-12-10 11:56._

### Verdict
approve with nits

### Findings
1. **[minor]** web/src/lib/robot.ts:1 — rule: code style / line length. The `import type { ... RobotRunStepOut, TaskOut }` line is now over 120 characters. Fix: wrap it over several lines like the other long imports in `web/`, if the formatter or lint config expects that.

2. **[nit]** web/src/lib/robot.ts:76-77 — two adjacent comment blocks (a JSDoc and a `/* */`) sit above one function. Fix: merge them into a single JSDoc. Also, `name_ar` is now required in the regenerated `api.d.ts`, so the "optional here" shim is only a defensive fallback. Say so in the comment, or drop the shim once the API always sends `name_ar`.

3. **[nit]** web/src/i18n/ar.json:68 — `stepTypes.agent_check` changed from "التحقق الآلي" to "تحقق الوكيل". This is unrelated to the three commit messages (robot step names, the agent panel's "workflow" label, the build env check). Fix: mention it in the PR body or move it to its own commit.

4. **[nit]** web/src/lib/agent-steps.ts:35 — `TOOL_KEY` sends every lowercase identifier through `t()`. If Refine's `translate` returns the key (not the fallback) for a missing entry, an unknown tool would show as `agent.tools.new_tool`. Fix: the test `agentToolLabel("new_tool", t)` passes with the project's own `translate`. Run one check against the real `useTranslate` path to confirm the fallback is used.

### Notes
- I checked the other `npm run build` callers. `security-weekly.yml` (web-baseline) copies `.env.example` to `.env.local` before building, and both required variables are set there. CI sets them explicitly. Neither breaks.
- `web/next.config.ts` now exports a function and a named `baseConfig`. The test imports `baseConfig` directly, so it keeps covering the headers. Next loads `.env*` files before it evaluates the config, so a value set in `.env.local` is seen by `assertBuildEnv`.
- `openapi.json` is not in this diff, yet `api.d.ts` now has `name_ar`. Confirm `openapi.json` on `main` already includes `name_ar` and the description text, since `web/` must not edit `openapi.json` and `gen:api` reads it.
- I did not run lint, typecheck or the tests. This review only read the diff and the workflow files.
