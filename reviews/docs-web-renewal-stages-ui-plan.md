# Review: docs/web-renewal-stages-ui-plan

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...4d8f432a8d96 on 2026-12-23 17:19._

### Verdict
approve with nits

### Findings
1. **[minor]** web/docs/renewal-stages-ui-plan.md:279 — rule coderabbit: **Include the link-sending fields in the proof contract.** The stage 5 table requests `link_sent_at` and `recipient_role`, but this proof shape includes neither field. Add them to the backend request so the resulting contract supports the listed data.
2. **[minor]** web/docs/renewal-stages-ui-plan.md:123 — rule coderabbit: **Identify stages by key, not array position.** For a ten-stage case without Masar, `stages[3]` identifies the original stage 6, not Nafath. The same problem affects the stage 5 and stage 10 paths; `stages[11]` is out of bounds. Use the stable stage key in these field references.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...6f7f79b8b87c on 2026-12-23 17:25._

### Verdict
approve with nits

### Findings
1. **[minor]** web/docs/renewal-stages-ui-plan.md:219 — rule coderabbit: **Stage 11 shows the asset's current expiry, not the case's own expiry.** Line 219 takes the stage 11 "new expiry" from `AssetItem.expiry_date`. A later renewal of the same asset overwrites that field. An older completed case would then show the later renewal's expiry as its own proof. The case response reads the same asset value. A second case also shows the wrong value. If the robot's `new_expiry_date` is missing, unreadable, or Hijri, `apply_new_expiry` leaves the asset unchanged. The model documents a renewal that closes without a readable expiry. The done state at line 213 would then show the previous expiry as the new one. Change the stage 11 design as follows: - Take the "new expiry" from that case's own `download_license` reading (`new_expiry_date`), not from the asset. Mark the required case field as MISSING in the contract until the API exposes it. - Define a display state for a case with no readable Gregorian date. That state must not show the asset's expiry. Name the state, its text, and the next action. Link it to the expiry-update path described in the asset model.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...bf79d8baf14e on 2026-12-23 17:32._

### Verdict
approve with nits

### Findings
1. **[minor]** web/docs/renewal-stages-ui-plan.md:214 — rule coderabbit: **Add a case-specific proof for manual expiry recovery.** If the robot cannot read the expiry, the plan directs the user to update the asset. The requested case proof, however, comes from the unreadable `download_license` result and explicitly excludes the asset’s expiry. The plan therefore does not specify how the manual action produces a valid case proof. Request a case-linked manual expiry record and define how it resolves the unreadable state.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
