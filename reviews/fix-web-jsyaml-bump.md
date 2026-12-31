# Review: fix/web-jsyaml-bump

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...6d7ab142bdb0 on 2026-12-31 10:30._

### Verdict
changes requested

### Findings
1. **[major]** web/pnpm-workspace.yaml:38 — rule coderabbit: Question: Does `web/pnpm-lock.yaml` still record the `4.3.2` override? If so, a frozen install can fail because the override no longer matches the lockfile. ([pnpm.io](https://pnpm.io/13.x/errors?utm_source=openai)) Check: Inspect the lockfile at this revision and run `pnpm install --frozen-lockfile` in `web/`. Confirm that the lockfile records `4.3.3` and the install succeeds.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...754bc25fff8c on 2026-12-31 10:32._

### Verdict
`approve with nits`

### Findings
1. **[minor]** web/pnpm-workspace.yaml:38 — rule 1.1: the override now pins `js-yaml` 4.3.3, while the same file keeps `minimumReleaseAge: 10080` (7 days) and the comment says `pnpm install --frozen-lockfile` re-checks the lockfile against it. If 4.3.3 was published less than 7 days ago, the CI `Web` job (frozen install) refuses it and the `Security - dependencies` job's `pnpm audit` stays red on this high advisory; the fix then cannot land yet. Fix: confirm in the PR body that `cd web; pnpm install --frozen-lockfile` and the Web/Security jobs ran green at this head (or bring the release date), and if 4.3.3 is younger than 7 days, wait for the age or ask the owner how to proceed.

### Notes
- Round 1's major (CodeRabbit: "does the lockfile still record the 4.3.2 override?") is answered by the lockfile: `web/pnpm-lock.yaml` records `overrides: '@hey-api/*>js-yaml': 4.3.3`, a single `js-yaml@4.3.3` under `packages` (valid `sha512-` length), and the snapshots of `@hey-api/json-schema-ref-parser@1.4.4` and `@redocly/openapi-core@1.34.24` both point at it; no `4.3.2` reference remains, so a frozen install stays consistent.
- Not a new direct dependency (version bump of an existing transitive package, `docs/DEPENDENCIES.md` "When this applies"), so no `## New dependency` section is owed; the `dependency-vetting` gate compares only `importers`.
- `web/AGENTS.md` forbids dependency upgrades without the owner's approval: record that approval for this security override bump in the PR body so the merge reviewer sees it.
- Files stay in `web/` (frontend ownership), no size/secret/API-contract impact; the new comment and override value do not affect `scripts/pnpm_gate.py` `config_problems()`, so `tests/test_pnpm_gate.py::test_the_real_lockfile_and_settings_pass` keeps reading the real `web/pnpm-workspace.yaml` as before.
