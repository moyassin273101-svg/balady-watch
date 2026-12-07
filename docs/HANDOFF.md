# HANDOFF — Balady Watch (للحساب الجديد أو أي agent)

> آخر تحديث: 2026-12-08. الملف ده بيكمّل الملفات التقنية، وفيه طريقة الشغل والسياق والحاجات المعلّقة.
> اقرا قبله: `AGENTS.md` ثم `docs/DESIGN.md` ثم `docs/DECISIONS.md` ثم `docs/API_CONTRACT_P2.md` ثم `docs/rpa/BALADY_ROBOT_CONTRACT.md`.

## 1. مين صاحب المشروع وإزاي بيحب يشتغل
- **محمد (Mohamed Alaa Taher Yassin)**: مدير قسم الأتمتة / RPA Business Analyst في **شركة درعة للتجارة** (حوالي 800 فرع في السعودية). خبرة UiPath و Power BI و Python و LLM.
- **اللغة:** بيتكلم **عامية مصرية**، والردود ليه تكون بالعامية المصرية. الكود والـ commits بالإنجليزي، ونصوص الواجهة عربي فصيح (المستخدمين سعوديين).
- **بيشتغل على Windows + PowerShell 5.1** (Windows Terminal)، و Python 3.11 متثبت عن طريق `uv` (مش `py`).
- **بيحب:** خطوات واضحة وأوامر جاهزة للنسخ، وشرح بسيط للمصطلحات التقنية، ويتنبّه لما خطوة معلّقة بقت جاهزة.
- **هو المدير:** بيوزّع المهام على الـ agents، ويراجع، و**الـ merge على main بإيده هو بس**.

## 2. هدف المشروع
منصة SaaS (RPA + Agentic) يشتغل منها **قسم التراخيص / العلاقات الحكومية** في درعة بالكامل، وبعدين تتباع لشركات تانية:
- أي ترخيص أو عقد باقي عليه **90 يوم أو أقل** تتفتحله حالة تجديد تلقائيًا.
- **Agent** يفحص ويقرر ويتحقق، و**روبوتات UiPath** تنفّذ على البوابات، و**مهام بشرية بالإيميل** للي محتاج إنسان (نفاذ، السداد، مستند ناقص)، وبعدها الـ Agent يتحقق ويكمل.
- **الأدمن يغيّر المسؤولين والصلاحيات من جوه المنصة** (Keycloak للهوية بس).
- **الإدارة لازم تشوف الاتنين في الـ Demo:** الجداول، ولوحة الـ Agent الحيّة (بيفكر في إيه، وقرر إيه، وليه).
- **المنصة مصممة تقبل منصات حكومية جديدة بسهولة** (Portal Adapter: نوع asset + template + روبوت + حساب بوابة).

## 3. الفريق وطريقة الشغل
| الدور | الأداة | الفولدر | الـ branches |
|---|---|---|---|
| Backend + منسّق | Claude Code | `C:\Users\pc\Downloads\balady-watch` | `feat/backend-*` / `fix/backend-*` |
| Frontend | OpenCode (DeepSeek V4.1 Flash Free) أو Claude لما حد OpenCode يخلص | `C:\Users\pc\Downloads\balady-watch-web` (git worktree) | `feat/web-*` / `fix/web-*` |
| مراجعة على GitHub | PR-Agent بموديل Gemini (`PR_AGENT_MODEL` = `gemini/gemini-3.5-flash-lite` أو 3.6) | — | — |
| مراجعة إضافية | Codex (حده المجاني رجع بعد 2026-12-22) | — | — |

- **الـ agents مش بيكلموا بعض.** التواصل عن طريق git: `AGENTS.md` (القواعد والملكية)، و`openapi.json` (العقد بين الـ backend والـ frontend)، ووصف الـ PRs.
- **بوابة المراجعة (hooks):** pre-commit (gitleaks + ruff + eslint)، و pre-push مراجعة مستقلة بموديل غير اللي كتب، وحد أقصى **3 جولات AI**. والبوابة بترفض أي commit كود بعد آخر جولة.
- **ترتيب المراجعين:** backend: deepseek → fallback مجاني → gemini → claude. web: claude → opencode/mimo.
- **`REVIEW_AUTHOR_MODEL_WEB` في `.env` بتاع `balady-watch-web` لازم يتغير حسب مين بيكتب الواجهة:** `deepseek-v4.1-flash-free` لـ OpenCode، و `claude` لـ Claude.
- **موافقة المالك:** `.\scripts\review.ps1 -OwnerApprove -Reason "..."`، يشغّلها **محمد بنفسه بس** من terminal تفاعلي (بترفض أي agent). بتتعمل لما تصليح ييجي بعد الجولة التالتة.
- **ممنوع على الـ agents:** `--no-verify`، أو الـ push على main، أو الـ merge، أو commit كود بعد آخر جولة. الملاحظات اللي فاضلة تتكتب في الـ PR تحت "Remaining review findings".
- **GitHub:** repo خاص `moyassin273101-svg/balady-watch` على الخطة المجانية (مفيش branch protection على GitHub، والحماية بالـ hook المحلي). يُفضّل GitHub Pro لو دخل شخص تاني.

## 4. سياق RPA وقرارات مهمة متاخدة
- روبوت **Balady_License** موجود (UiPath، REFramework، دخول بنفاذ). بيتشغّل **attended من UiPath Assistant**.
- **حساب بلدي واحد** على كل السجلات التجارية، وعليه **قفل**: تشغيلة روبوت واحدة في المرة، والباقي في طابور.
- **موظف واحد بس (robot operator)** هو اللي يشغّل كل الروبوتات، على جهاز واحد عليه Assistant و Robot JS add-on و license attended واحدة. زرار "تشغيل الروبوت" يظهر له هو بس.
- التشغيل من المتصفح عن طريق **UiPath Robot JavaScript SDK**. (تشغيل attended من Orchestrator مش ممكن حسب توثيق UiPath.)
- **مفيش تعهدات** في فورم تجديد بلدي.
- **الدفع دايمًا بإيد إنسان**: الروبوت يقف عند صفحة السداد ويبعت المبلغ ورقم سداد، والمحاسب يدفع. الـ Agent معندوش أي أداة دفع أو قبول شروط أو مسح.
- لو التاب اتقفل والروبوت شغال: الـ run يتسجل failed، والقفل يتفك.
- المنصة هتشتغل على **HTTPS**.
- الـ retry التلقائي في Orchestrator **مقفول**، والمنصة هي اللي تقرر إمتى تعيد (عشان ميتقدمش طلبين).

## 5. الوضع الحالي (2026-12-08)
- ✅ P1 كله، و P2.0 (docs)، و P2.1 (cases + endpoints)، و P2.2 (RPA Bridge)، وبوابة المراجعة، وموافقة المالك، و frontend scaffold + شاشات الـ demo.
- ✅ **Backend: P2.2** (robot bridge + الزراير + القفل + robot diagnostics + Portal Adapters): PR #16 اتعمله merge.
- 🔄 **Backend: P2.3 على PR-ين:** (أ) `feat/backend-agent-read-api`: `GET /cases/{id}/agent-steps` و `GET /me/tasks` و SSE حقيقي بسيط (`case_events`) و `openapi.json`، عشان الواجهة تربط. (ب) `feat/backend-agent-core`: منطق الـ Agent في `agents/renewal/` (Pydantic AI، و Langfuse اختياري): `run_check()` + 5 tools بس + حد الثقة + تسليم لإنسان؛ التفاصيل في `docs/DECISIONS.md` (2026-12-08). (أ) اتعمله merge (#19)، و(ب) كمان (#21). بعده `fix/backend-agent-followups`: قفل الـ hand-off بسبب إجباري، `check_status` قبل أي تقديم جديد، تصعيد بعد 3 تشغيلات فاشلة، حد عطل الـ LLM، قفل `run_check`، وأنواع الـ SSE في `openapi.json`.
- 🔄 **Frontend: `feat/web-api-wiring`**: ربط تسجيل الدخول (oidc-client-ts) و dashboard و assets و cases بالـ API الحقيقي. لوحة الـ Agent والروبوت ومهامي لسه mock. ⚠️ لازم يعمل merge لـ main ويحدّث `AssetKind` (بقى string من `GET /asset-kinds`).
- **الترتيب الجاي:** P2.3 (Agent Core بـ Pydantic AI + Langfuse) ← P2.4 (Temporal + SSE) ← P2.5 (مهام بشرية بالإيميل) ← P2.6 (demo end-to-end) ← P3 (الواجهة الكاملة) ← P4 (صلاحيات متقدمة) ← P5 (Pilot بلدي) ← P6 (سلامة والسجل التجاري/Wathq) ← P7 (عقود الصيانة والنظافة + D365) ← P8 (SaaS).
- **الهدف:** Demo للإدارة (جداول + Agent + روبوت شغالين مع بعض)، وبعده Pilot على 5–10 فروع.

## 6. حاجات معلّقة (افكره بيها لما تيجي)
- [ ] **بعد 2026-12-22:** مراجعة Codex إلزامية على PRs الـ auth والصلاحيات والـ tokens (#6، #8، #10، #13، و PR الـ robot bridge، و PR الـ frontend اللي فيه تسجيل الدخول). الجدول في `AGENTS.md` ("Codex review owed").
- [x] **مستخدم `robot.operator@deraah.test`** اتضاف للـ Keycloak realm. الـ realm بيتعمله import مرة واحدة بس، فعلى جهاز شغال قبل كده: `.\scripts\infra.ps1 reset` (بيمسح بيانات الـ infra المحلية) أو ضيف المستخدم من Keycloak admin.
- [ ] **تجربة Robot JS على جهاز محمد** بصفحة robot diagnostics (HTTPS، البورت، اتصال Assistant).
- [ ] **الـ IT في درعة:** Robot JS add-on + attended license على جهاز الـ robot operator.
- [x] **bug الـ MERGE_HEAD** في pre-commit جوه الـ worktree: اتصلّح في PR #16 (`98e356b`).
- [ ] **وثيقة قسم العلاقات الحكومية** (Claude Doc): اتبعتت لهم يكتبوا خطواتهم اليدوية لكل معاملة. لما يملوها، تتحول لـ templates وروبوتات.
- [ ] **شروط استخدام البوابات** تتراجع مع القانونية قبل P5.

## 7. دروس اتعلمناها (عشان متتكررش)
- الأوامر لازم تتشغّل من جوه فولدر المشروع، مش من `C:\Users\pc`.
- قبل أي `pip install`: لازم `(.venv)` بتاع المشروع يكون ظاهر. `uv` اللي في الـ PATH جاي من venv بتاع **hermes-agent**، وده سبّب تثبيت في المكان الغلط مرة.
- git فتح **Vim** في merge: `git config --global core.editor notepad`. وللـ merge في الـ worktree استخدم `git merge origin/main --no-edit` (و `--no-verify` بإيد المالك بس لو الـ hook وقع).
- **OpenCode:** بيفهم عربي، و**حده المجاني بيخلص بسرعة** (على مستوى الحساب كله). لما يخلص، كمّل بـ Claude وغيّر `REVIEW_AUTHOR_MODEL_WEB`.
- **Gemini** ساعات بيرجّع 503 (ضغط)، فغيّر `PR_AGENT_MODEL` لموديل أخف.
- `gh pr merge` من الـ backend بيفشل في مسح الـ branch المحلي لو الـ worktree واقف عليه، وده عادي.
- **متشغّلش جلسة fork أو جلستين Claude على نفس الفولدر.** حصل commit مجهول بسبب ده.
- الواجهة تتفتح على `http://localhost:3000` (مش `127.0.0.1`) بسبب redirect URIs بتاعة Keycloak.
- الـ backend: `.\scripts\infra.ps1 up` ثم `uvicorn api.main:app --reload`، و Postgres على `127.0.0.1` (مش `localhost`، بيعلّق 8 ثواني على Windows).

## 8. الملفات اللي تقراها بالترتيب عشان تكمل على نفس النمط
1. `docs/HANDOFF.md` (الملف ده)
2. `AGENTS.md`
3. `docs/DESIGN.md`
4. `docs/DECISIONS.md`
5. `docs/API_CONTRACT_P2.md`
6. `docs/rpa/BALADY_ROBOT_CONTRACT.md`
7. `docs/REVIEW_CHECKLIST.md`
8. آخر ملفات في `reviews/` + الـ PRs المفتوحة (`gh pr list`)
