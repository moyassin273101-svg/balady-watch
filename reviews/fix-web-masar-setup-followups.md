# Review: fix/web-masar-setup-followups

**Reviewed by:** round 1: groq (groq/openai/gpt-oss-120b)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: groq (groq/openai/gpt-oss-120b) - origin/main...e3500045cbd8 on 2026-12-22 10:54._

### Verdict
changes requested

### Findings
1. **[blocker]** `web/src/lib/robot-form.test.ts:line 207` — rule 1.1: The new test expects `refusalField` to point at the account before the action for create requests, reflecting the API's validation order. However, the implementation of `refusalField` has not been updated to check the account first, so the test will fail and the change does not actually enforce the intended behavior. **Fix:** modify `refusalField` (in the production code) to evaluate the account validation before the action validation for create operations.
2. **[major]** `web/src/components/robot/robot-account-field.tsx:line 23‑27` — rule 2.2: The comment now states that “on edit only loading shows (the account cannot change)”. The UI component must actually suppress the empty and failed list messages when `isEdit` is true. If the component still renders those messages on edit, the documentation will be misleading and the UI will not match the described behavior. **Fix:** ensure the component conditionally hides the empty/failure UI when `isEdit` is true, leaving only the loading state.
3. **[major]** web/src/lib/robot-form.ts:140 — rule 8.1: New behavior (reordered refusal field logic) is introduced but there are no accompanying unit tests to verify the changed ordering. Add tests covering scenarios where an unknown account or step mismatch should take precedence over a missing action, and vice‑versa.
4. **[minor]** `docs/features/masar-batch.md:line 71‑73` — rule 7.3: The Arabic phrasing for the “empty” and “failed” states now includes “Save disabled for a new robot (on edit the account is read‑only: no note, Save stays enabled)”. This sentence is long and could be split for readability, but it does not break any rule. **Fix (optional):** re‑wrap the sentence for better line length compliance.
5. **[minor]** web/src/lib/robot-form.ts:139 — rule 7.1: The added comment is in English while user‑facing text (error messages, UI strings) must be in Modern Standard Arabic. Although this is a code comment, consider translating it to Arabic for consistency with project conventions.

### Notes
- Reviewed in 2 part(s) of the diff (Groq token limit); every part was reviewed.
- The added documentation clarifies the order of validation and UI behavior; ensure the code matches these statements.
- No new security concerns or secret data were introduced.
- All new test code includes proper type hints and follows the project’s naming conventions.
- The refactored logic appears sound, but ensure that any downstream code that relied on the previous ordering still behaves correctly.
