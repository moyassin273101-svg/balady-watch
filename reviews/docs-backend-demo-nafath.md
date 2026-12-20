# Review: docs/backend-demo-nafath

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free)  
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
