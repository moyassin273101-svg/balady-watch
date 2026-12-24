# Review: docs/web-stages-plan-additions

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...93dc438e76c4 on 2026-12-24 10:57._

### Verdict
changes requested

### Findings
1. **[major]** web/docs/renewal-stages-ui-plan.md:349 — rule coderabbit: **The public upload page has no deadline source that matches the portal deadline.** The page must show the deadline. Its info response returns only `expires_at`, the upload link's expiry. The plan defines the portal deadline as `CaseDetail.portal_deadline_at`, and the page does not receive that field. The plan does not state that a link's `expires_at` equals the portal deadline, or how the link lifetime is chosen. An implementer can therefore show a link expiry that differs from the portal deadline. Either return the portal deadline in the `POST /upload-links/info` response, or define the link's `expires_at` so that it always equals the portal deadline. Name one of these as the required behavior before implementation.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...d0e9ea25e627 on 2026-12-24 11:00._

### Verdict
approve with nits

### Findings
1. **[minor]** web/docs/renewal-stages-ui-plan.md:358 — rule coderabbit: **Build refusal messages from the returned limits.** If `max_bytes` is 5 MB, the page rejects a 6 MB file but says it exceeds 10 MB. Likewise, the listed types can differ from `accepted_types[]`. Use the returned values in both messages.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...e17be0380533 on 2026-12-24 11:04._

### Verdict
approve with nits

### Findings
1. **[minor]** web/docs/renewal-stages-ui-plan.md:337 — rule coderabbit: **Provide a recovery path after a page refresh.** After the page removes the fragment, refreshing it clears the in-memory token. The recipient cannot continue from the refreshed page, even if the link remains valid. Add a recovery state that tells the recipient to reopen the original link, or specify a reload-safe session that preserves the link’s expiry and revocation rules.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
