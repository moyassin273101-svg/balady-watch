# Review: feat/web-followups

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...5715a49a76e8 on 2026-12-23 11:04._

### Verdict
changes requested

### Findings
1. **[major]** web/e2e/demo-path.spec.ts:30 — rule coderabbit: <!-- cr-reachability --> **Sensitive Data Exposure** **Reachability:** Unreachable **Exploitability:** Difficult **CWE:** [CWE-532](https://cwe.mitre.org/data/definitions/532.html) — Insertion of Sensitive Information into Log File **A failed password fill can write `KC_DEMO_PASSWORD` to the test output.** Line 30 passes `demoPassword()` to Playwright's `fill`. Playwright 1.66.0 logs the fill value before it checks that the input is editable. If the input stays disabled, the action times out and includes that log in its error. The list reporter then prints the error. The trace, screenshot, and video settings do not disable this path. A failed run can therefore expose the demo password, which breaks the documented "never printed" guarantee. A failed password fill must not expose the secret. The value must stay out of action logs and error text.
2. **[minor]** web/e2e/demo-path.spec.ts:32 — rule coderabbit: **The sign-in wait ignores `SMOKE_BASE_URL`.** Line 32 waits only for `localhost:3000/dashboard`. With another base URL, such as `http://localhost:3100`, this wait fails even when the dashboard loads. The shipped Keycloak realm allows redirects and web origins only for `http://localhost:3000`, so sign-in from another origin is rejected before the dashboard loads. Allow the origin in the realm and in `WEB_ORIGINS`, and match the dashboard URL without a fixed host. Either make the documented `SMOKE_BASE_URL` option work end to end, or document that only `localhost:3000` is supported.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...8e990eb72a99 on 2026-12-23 11:16._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...445b7416dd58 on 2026-12-23 11:39._

### Verdict
approve

### Findings
None.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
