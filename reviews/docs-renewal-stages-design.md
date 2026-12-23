# Review: docs/renewal-stages-design

**Reviewed by:** round 1: coderabbit-cli (coderabbit-cli); round 2: coderabbit-cli (coderabbit-cli); round 3: coderabbit-cli (coderabbit-cli); round 4: owner (Mohamed Yassin <moyassin273101@gmail.com>); round 5: owner (Mohamed Yassin <moyassin273101@gmail.com>)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 5:** owner approval by Mohamed Yassin <moyassin273101@gmail.com> (not an AI review)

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

## Round 2

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...58d8b58abe31 on 2026-12-23 09:58._

### Verdict
changes requested

### Findings
1. **[major]** docs/features/renewal-stages-design.md:67 — rule coderabbit: **Allow the Nafath human step to finish before proof exists.** Section 2.3 requires `nafath_approval` to finish before `nafath_verify` supplies the stage proof. This rule instead rejects the human step when that proof is absent. Define the exception and enforce stage proof before the stage finishes.
2. **[minor]** docs/features/renewal-stages-design.md:15 — rule coderabbit: **Use one proof requirement for Nafath.** This table says the person's confirmation can prove stage 4. Section 2.3 says confirmation alone is never proof. Align the table with the selected rule so an implementer can enforce it.
3. **[minor]** docs/features/renewal-stages-design.md:194 — rule coderabbit: **The needs-action page omits open closure decisions.** The new page lists only stages in `needs_human` or `blocked`. A closure decision has no stage, so it does not appear on the page. The page is described as showing "everything my scope waits on", so this omission is a gap. Define how a closure decision appears on the page. For example, use a stage-less row or a case-level row, and state that row in the table. The assigned licensing manager can still see the decision in `GET /me/tasks`, because that endpoint lists the caller's assigned open tasks. The gap affects other users in the branch scope who should see what the scope waits on.
4. **[minor]** docs/features/renewal-stages-design.md:196 — rule coderabbit: **The v5 mapping drops the Nafath robot step that stage 4 requires.** Stage 4 needs a robot reading as its proof, but the v5 mapping only adds the human `nafath_approval` step. A v5 case built from this table cannot store the proof that makes stage 4 `done_with_proof`. The switch prerequisites in §6 also omit the stage 4 robot, so a tenant can enable v5 without it. Add the `nafath_verify` row to the mapping. Add the stage 4 robot to the switch prerequisites. Add its robot action to §7, because §7 currently defines no action that reads Nafath approval.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 3

_Reviewer: coderabbit-cli (coderabbit-cli) - origin/main...e2f60e3d1826 on 2026-12-23 10:13._

### Verdict
changes requested

### Findings
1. **[major]** docs/features/renewal-stages-design.md:75 — rule coderabbit: **The design leaves no way for a person to record the Balady request number when closing `submit_renewal` by hand.** Stage 3 requires a Balady request number and a screenshot. The design says a missing step output is refused with `409 PROOF_MISSING`, and a person's completion without its proof is refused. The design does not name any field, screen, or rule that lets the person enter the request number. A manual closure therefore has two outcomes. Either it is refused and cannot be completed, or it finishes with only a screenshot and a note, and stages 3–6 then lack the number they need. The design should define how the person records `portal_request_no` on this path. <details> <summary>Step by step</summary> 1. The design requires the Balady request number and screenshot as the proof of `submit_renewal`. (docs/features/renewal-stages-design.md:68-71, 84) 2. A missing step output is refused with `409 PROOF_MISSING`. A person's completion without its proof is refused. (docs/features/renewal-stages-design.md:75-77) 3. Robot work that fails can be handed to a person. The submission guard hands the task to a person with `hand_to_human`. (app/services/robot_guards.py:102-127, call at lin
2. **[minor]** docs/features/renewal-stages-design.md:88 — rule coderabbit: **Stage 7 proof names a column that the approval path never writes.** Approving `approve_fees` stores the decision in `tasks.check_result` and the `task.approve` audit row. `tasks.outcome` stays empty. A future engine that gates stage 8 on row 7 would find no proof there. Update row 7 to name the stores that the code writes. <details> <summary>Step by step</summary> 1. A reviewer approves `approve_fees`. The approval step declares no outcomes. (app/portals/adapters/balady.py:25-26) 2. `decide()` takes the approve branch. It sets `state`, `note`, `completed_by`, `completed_at`, and `check_result`, then calls `touch`. (app/services/human_tasks.py:139-175) 3. `touch` only flushes the session and emits a stream event. It does not set `outcome`. (app/services/handoff.py:44-47) 4. `decide()` records the audit row `task.approve`. (app/services/human_tasks.py:170-172) 5. **Row 7 names `tasks.outcome` as the stored proof.** The approve path leaves that column empty, so a gate that follows row 7 has nothing to read. (docs/features/renewal-stages-design.md:88; docs/features/renewal-stages-design.md:72-74) **Expected** — Row 7 names the columns that the approval writes. **From code** — The app
3. **[minor]** docs/features/renewal-stages-design.md:159 — rule coderabbit: **The design does not define recovery after `PORTAL_REFUSED_FILE`, and resubmission can reattach the refused file.** When `attach_documents` returns `PORTAL_REFUSED_FILE`, the case stage becomes `blocked`, but no step resolves it. Stage 5 upload links are one-use and are revoked once stage 5 is done, so no new link is issued. On resubmission, stage 5 files are relinked automatically whenever they are still valid. The design does not exclude a file that Balady refused from relinking. The same refused file can therefore be attached to the new attempt and refused again. The design must define the required behavior for: - how a refused or wrong stage 5 file is replaced: a new link, a reopened `request_documents` step, or a manual upload; - whether a file that Balady refused is excluded from relinking; - what the case does before the 5-day deadline, when it is `blocked` and no decision is defined. <details> <summary>Step by step</summary> 1. The `attach_documents` robot returns `PORTAL_REFUSED_FILE`. (docs/features/renewal-stages-design.md:236-240) 2. The case stage becomes `blocked` on a portal refusal. The licensing manager and admin are notified. No resolution is defined. (docs/featu
4. **[minor]** docs/features/renewal-stages-design.md:152 — rule coderabbit: **The resubmission design does not say how the Balady robot should treat an expired open request.** The design requires a resubmission to file a new Balady request with a new request number. The robot contract tells `submit_renewal` to adopt any open renewal request for the license and never submit twice. The design does not say whether the expired request is closed on the portal, and it does not say that the adopt rule is suspended for a resubmission. If the expired request is still listed as open, a resubmission can be recorded as attempt N+1 under the old request number, without a new submission. The design should state the portal state after expiry and how the `check_existing_request` rule applies to a resubmission. <details> <summary>Step by step</summary> 1. The design sets a five-day document deadline. At expiry, a resubmission reopens stage 3 with a new request number and starts attempt N+1. (docs/features/renewal-stages-design.md:152-158) 2. The contract's `check_existing_request` step reads any open renewal request for the license into `request_number`, sets `already_submitted = "true"`, and skips the submission. The contract states that a re-run never submits twice. (doc
5. **[minor]** docs/features/renewal-stages-design.md:144 — rule coderabbit: **The day-4 escalation can fire at or after expiry when the configured deadline is 4 days or less.** `RENEWAL_DOC_DEADLINE_DAYS` is configurable, but the reminder and escalation days are fixed at 2 and 4. If the configured value is 4, the escalation and the expiry happen on the same day. If it is 1 to 3, the escalation happens after the case has already blocked. The day-2 reminder has the same problem at values of 2 or less. The design does not define how these days relate to the deadline, and it does not limit the configured value. Define the reminder and escalation as offsets from the deadline, or state the minimum deadline length that keeps the escalation before expiry.

### Notes
- Reviewed by the CodeRabbit CLI 1.20261221.1 (`review --agent --fresh --base`, project rules passed with `-c`); severities mapped as in docs/REVIEW_GATE.md.

## Round 4

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...3dc38811dd0e on 2026-12-23 10:52._

### Verdict
owner approval

### Reason
design doc only (no code); round-3 major (manual Balady submission proof endpoint) and 4 minors fixed in 3dc3881; reviewed by architect

### Approved commits
- 3dc3881 docs: review round 3 - stage 3 by hand, stage 7 proof stores, deadline reminders as fractions, refused files, resubmission on Balady

### Findings
None.

## Round 5

_Reviewer: owner (Mohamed Yassin <moyassin273101@gmail.com>; owner approval, not an AI review) - origin/main...0be1b09aeadb on 2026-12-23 12:40._

### Verdict
owner approval

### Reason
owner answers section only (docs): the 10 decisions agreed with the architect

### Approved commits
- 0be1b09 docs: owner answers (2026-12-23) to the open questions of the stages design

### Findings
None.
