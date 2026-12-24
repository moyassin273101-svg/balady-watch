# Review: docs/web-stages-plan-additions

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...93dc438e76c4 on 2026-12-24 10:57._

### Verdict
changes requested

### Findings
1. **[major]** web/docs/renewal-stages-ui-plan.md:349 — rule coderabbit: **The public upload page has no deadline source that matches the portal deadline.** The page must show the deadline. Its info response returns only `expires_at`, the upload link's expiry. The plan defines the portal deadline as `CaseDetail.portal_deadline_at`, and the page does not receive that field. The plan does not state that a link's `expires_at` equals the portal deadline, or how the link lifetime is chosen. An implementer can therefore show a link expiry that differs from the portal deadline. Either return the portal deadline in the `POST /upload-links/info` response, or define the link's `expires_at` so that it always equals the portal deadline. Name one of these as the required behavior before implementation.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
