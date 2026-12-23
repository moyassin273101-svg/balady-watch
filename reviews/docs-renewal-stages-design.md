# Review: docs/renewal-stages-design

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...c909b176563e on 2026-12-23 09:47._

### Verdict
changes requested

### Findings
1. **[major]** docs/features/renewal-stages-design.md:90 — rule coderabbit: **Provide a way to verify Nafath before stage 4 finishes.** If the robot cannot observe approval, the human confirmation is not proof. The proof rule therefore refuses to finish stage 4, so the next stage cannot start to verify the confirmation. Define a verification path that can run before stage 4 finishes.
2. **[major]** docs/features/renewal-stages-design.md:133 — rule coderabbit: **Resubmission does not define which earlier stage proofs are reset.** Section 4 reopens stage 3 with a new request number and deadline. It does not state the status of stages 4–6, and it does not say whether their proofs from the earlier request still count. The proof rule in section 2.2 accepts any stored proof for a stage, so proofs from the earlier request can still satisfy stages 4–6. The case can then reach stage 7 without new proof for the new request. The required behavior is a defined reset rule for stages 3–6: which proofs are invalidated, which may be reused, and how each proof is bound to the new request number. The choice between reusing and re-collecting documents is an owner decision, so the design should record the rule without choosing for the owner.
3. **[minor]** docs/features/renewal-stages-design.md:220 — rule coderabbit: **Choose one method for upload-link information.** The table specifies `GET /upload-links/info` but also says the token goes in the body via POST. Specify `POST` if the token must be in the request body, so clients and the route use the same contract.
4. **[minor]** docs/features/renewal-stages-design.md:53 — rule coderabbit: **Stage 5 waits on uploads but is not listed as needing action.** The status rules classify a stage that waits on external people as `running`. The needs-action page lists only `needs_human` and `blocked` stages. A stage waiting for uploads can therefore leave the page during its 5-day window, which the design's own stage 5 example does not allow. Define a `needs_human` case for stage 5 while either file is missing. The stage 5 example in the same document already expects this status.
5. **[minor]** docs/features/renewal-stages-design.md:58 — rule coderabbit: **Stage 5 and closure-path stages can show as `done_with_proof` under the rule at lines 58-59.** The sentence calls stage 5 a skipped stage. §5 skips only the certificate request, so the lease contract is still required. The §2.1 definition of `done_with_proof` requires every step to be done and the stage's proof to be present. Read literally, stage 5 can show as done while the lease contract is missing. Closed cases can also show stages 3-12, which were never performed, as done. The §3 per-stage and per-status counts would then include them as done. Decide and state the required behavior: - Stage 5 is `done_with_proof` only when both the lease contract and the certificate are present. Describe the skip as applying to the certificate step only. - Closed cases either use a status other than `done_with_proof`, or the document states that skipped stages count as done. In that case, it must also say how the counts separate them. - The reason text is not a document. Say whether it counts as proof.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.
