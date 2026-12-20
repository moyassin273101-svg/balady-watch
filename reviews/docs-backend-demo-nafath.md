# Review: docs/backend-demo-nafath

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: opencode (opencode/deepseek-v4.1-flash-free)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...34e9740c6770 on 2026-12-20 12:42._

### Verdict
`approve with nits`

### Findings
1. **[nit]** docs/DEMO_SCRIPT.md:104 — rule 1.1: the button is named **تم** here, but the same document (§4 row 5, line 117) and the product call it **تم التنفيذ** (`tasks.markDone`, `web/src/i18n/ar.json:119`); bold **تم** reads like a literal label a presenter may look for. Fix: write `الضغط على **تم التنفيذ**`.
2. **[nit]** docs/DEMO_SCRIPT.md:104 — rule 1.1: HAS-002 is seeded at «الدخول وتقديم طلب التجديد» with no Nafath task yet (`app/services/demo.py:192-193` runs nothing past `submit_renewal`); the sentence reads as if the Nafath task is already on screen when the manager opens HAS-002 in §3. Fix: make the moment explicit, e.g. «عند تشغيل الروبوت تُفتح مهمة نفاذ لسارة ويغلقها الروبوت نفسه بعد نجاح الدخول؛ لا تطلب منها الضغط على **تم التنفيذ**».

### Notes
- The claim is accurate against the code and decisions: `app/services/nafath.py:73-79` closes the task when the robot reports `login_nafath_requested` `success` for that run (audit `task.nafath_confirmed`, note «أكّد الروبوت إتمام موافقة نفاذ»), and `DEMO_NAFATH_OWNER` is `licensing.manager@deraah.test` (سارة, `app/services/seed.py:69-71`). With `RPA_MOCK_SCENARIO=ok` the mock emits `login_nafath_requested` running then success (`orchestrator/mock.py:45-59`), so the open/close happens in the demo.
- Precision: it is the platform that closes the task, from the robot's success callback, not the robot writing directly; «يؤكّده الروبوت فيغلقها النظام» is the exact mechanism if you want it.
- Docs-only change in the backend session's area (`docs/`); no `docs/features/` update needed (§10.1, docs).
- Surrounding list items wrap at ~100 columns; line 104 is one long line — harmless, just unlike items 4–6.

## Round 2

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...349b6cdbb37d on 2026-12-20 12:44._

### Verdict
`approve with nits`

### Findings
1. **[nit]** docs/DEMO_SCRIPT.md:104 — rule 1.1: §3 is performed as `licensing.manager` (سارة herself, line 98), but the **تشغيل الروبوت** button belongs to `robot.operator` only (§2 line 73; the run button is not shown to the licensing manager), and the new item says «عند تشغيل الروبوت» without saying who presses it or that the presenter has to switch session — so a presenter following §3 cannot make the Nafath task appear, and «لا تطلب منها» reads oddly when "her" is the account the presenter is signed in as. Fix: name the actor, e.g. «عند ضغط مشغّل الروبوت `robot.operator` على **تشغيل الروبوت** تُفتح مهمة نفاذ لسارة، ويؤكّد الروبوت نجاح الدخول فيغلقها النظام؛ لا تطلب منها الضغط على **تم التنفيذ**».
2. **[nit]** reviews/docs-backend-demo-nafath.md:1 (commit `458a410`) — rule 7.5: the commit prefix `review:` is not one of the conventional prefixes (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`, `ci:`), and skill `review-round` fixes the wording for this commit as `docs: review round N (<reviewer>) for <branch>`. Fix: use `docs: review round 1 (opencode) for docs/backend-demo-nafath` (the file content itself is fine).

### Notes
- The claim is accurate against the code: `app/services/nafath.py:56-79` opens the Nafath task on `login_nafath_requested` `running` for the account's Nafath owner (`licensing.manager@deraah.test`, `app/services/seed.py:69-71`) and closes it when that same run reports `success` (audit `task.nafath_confirmed`); `app/services/robots.py:476-478` runs that before the commit that wakes the workflow, so the engine finds the task already open and does not open a second one. «يؤكّد الروبوت نجاح الدخول فيغلقها النظام» is the exact mechanism.
- With `RPA_MOCK_SCENARIO=ok` and `RPA_MOCK_STEP_SECONDS=2` (`orchestrator/mock.py:44-59`), the open/close really happens in the demo, about two seconds apart — nothing for the presenter to do on the phone.
- Both round-1 nits are addressed by `349b6cd` (label **تم التنفيذ**, and the moment of opening now explicit); nothing left open from round 1.
- Docs-only change inside the backend session's area (`docs/`), so §10.1 handoff and §10.3 security review are N/A; no `openapi.json`/`web/` output involved.
- `349b6cd` changes a file outside `reviews/` after the reviewed commit, so `scripts/review_gate.py` will refuse the push until this round is committed into `reviews/docs-backend-demo-nafath.md` — expected, just remember to commit the file before pushing.
