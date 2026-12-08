# Review: fix/backend-arabic-copy

**Reviewed by:** round 1: claude (claude/claude-sonnet-5-5); round 2: claude (claude/claude-sonnet-5-5)  
**Checklist:** docs/REVIEW_CHECKLIST.md  
**Round 2 moved to claude/claude-sonnet-5-5:** opencode/deepseek-v4.1-flash-free: usage/rate limit reached; opencode/mimo-v2.6-flash-free: usage/rate limit reached; gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

## Round 1

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...bfaa01c46b89 on 2026-12-08 16:33._

### Verdict
changes requested

### Findings

1. **[major]** tests/test_cases.py:~73 — rule 7.5/8: the edited line `"balady", BALADY_RENEWAL.version, True)` is likely over the 100-col ruff limit, and `tests/test_cases.py` is edited in a way that makes the template-version assertion tautological (version compared to itself). Fix: keep a literal `2` in the first test so an accidental version change fails, and wrap the line.

2. **[major]** app/services/robot_guards.py:~77 — rule 7.2 (MSA): "لازم التأكد من حالة الطلب على البوابة قبل تقديم جديد" was left with "لازم", and tests/test_robots.py/app/services/robots.py:~(record_step) keep "لازم تكون PNG أو JPEG وأقل من 5 ميجابايت", app/services/robot_registry.py's `update_definition` etc. are fine, but `"لازم"` is colloquial-leaning, and the guard test list in `tests/test_arabic_copy.py` doesn't include it. Fix: use "يجب" and add "لازم" to `COLLOQUIAL`.

3. **[major]** tests/test_auth_api.py:~83 — rule 7.2: the `Down` verifier still raises `TokenError("خدمة تسجيل الدخول مش متاحة", 503)` ("مش"). It is inside `tests/`, which the scanner does not cover, but the code under test now uses MSA. Fix: update to "غير متاحة" for consistency (minor if left).

4. **[major]** app/services/email_render.py:1-6 — rule 7 file/format: the module docstring now has a line far above 100 columns ("autoescaped, the plain-text part is not … Times are shown in Riyadh time…"), which fails ruff E501 in the pre-commit hook. Fix: rewrap the docstring.

5. **[minor]** tests/test_arabic_copy.py — rule 8.1: the scanner is incomplete. `COLLOQUIAL` contains "بس", "تاني", "ليه", "لحد", "فين" that are fine as detection, but it will false-positive on standard words: "ليه" is not an MSA word, but "بس" etc. are acceptable; the real gap is the `PREFIXES` regex `ماا`/`بيت`: "بيت" prefix with `STANDARD_WORDS={"بيت"}` only exempts the exact word, so "بيانات" (starts "بيا", fine) but "بيتا"-prefixed words and "هيئة" (`هيت`? no) are OK; however `^ات` is **not** in PREFIXES as a bare prefix check combined with `STANDARD_STEMS` that exempts almost every `ات…` stem, so colloquial "اتقفلت"/"اتخصم"/"اتحوّل"/"اتبعت" slip through (`اتق`, `اتخ`, `اتح`, `اتب` are all whitelisted). Fix: whitelist whole words (e.g. اتخاذ، اتصال، اتفاق، اتجاه، اتحاد) rather than stems.

6. **[minor]** app/services/robots.py (record_step) — rule 7.2: "صورة الشاشة لازم تكون PNG أو JPEG…" left with "لازم" (same as finding 2).

7. **[minor]** README.md — rule 7.2: only the table was updated; the surrounding Arabic in the README (e.g. "اختبر الإعداد قبل ما تستخدمه", "بيبعت … ويقول شغال ولا لأ") is still colloquial. Fix: either rewrite or state README is out of scope.

8. **[minor]** app/services/email_render.py `_TEXT` — rule 5 (security): disabling autoescape for the plain-text template is correct for the link, but `name`, step name, branch name and the reason are now unescaped in text/plain; the test asserts `"<b>أحمد</b>" in email.text`. This is acceptable for text/plain, but note header-injection is not affected. No change needed beyond noting it in the PR.

9. **[nit]** docs/DESIGN.md — the step table was changed only for step 8; the rest of DESIGN.md remains colloquial ("5 دقايق", "إيه"). Fine if intentional.

### Notes
- Template bump to v2 is correctly documented in DECISIONS.md; verify that `ensure_templates` deactivates v1 without affecting running cases (covered by `test_new_version_deactivates_the_old_one`).
- Findings 1 and 4 are stated from reading the diff only; I did not run ruff or pytest, so please confirm the line lengths.
- Several items above (2, 6) point at the same root cause: "لازم" missing from the scanner's list.
- The migration of the template version also means `tests/test_cases.py::test_templates_are_written_once_from_code` now depends on the constant; see finding 1.

## Round 2

_Reviewer: claude (claude/claude-sonnet-5-5; after opencode/deepseek-v4.1-flash-free: usage/rate limit reached, opencode/mimo-v2.6-flash-free: usage/rate limit reached, gemini/gemini-3.8-flash: exited with code 1: gemini failed: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}) - origin/main...d143bd744903 on 2026-12-08 16:35._

### Verdict
approve with nits

### Findings
1. **[minor]** app/services/email_render.py:1-5 — rule 7.2 / file-size rule: the module docstring's last line was extended into a single very long line (well over 100 chars), and the docstring now describes the autoescape change in the middle of an unrelated sentence. Fix: re-wrap the docstring so each line stays within the repo's line length (ruff E501 may flag it).

2. **[minor]** README.md (the table rows and the Arabic prose around them) — rule 7.2: the user-facing README still contains many colloquial Arabic passages (e.g. "اختبر الإعداد قبل ما تستخدمه", "بيبعت صورة بيضا", "رد مش JSON", "مفيش نت", "الفرع الموجود يتعرف بالكود"). The diff edits only the error-table "message" column and leaves the "السبب" column and the surrounding text colloquial, so the same table mixes the two registers. This is documentation rather than user text under `app/`, and the checker does not scan it. Fix: either convert the touched table fully (the "السبب" column) or state in the PR that README is out of scope.

3. **[minor]** tests/test_arabic_copy.py:19-27 — rule 8.1: the allowlist and the denylist are coarse. `"بس"`, `"حاجة"`, `"ليه"` and `"تاني"` can be valid Arabic in other contexts: "ليه" would also match "ليه" in quotes, and "تاني" is a colloquial form of "ثاني". Since the scan is limited to literals under `app/`, `api/`, etc., false positives are likely to be rare, but `PREFIXES` `^(ات|...)` is applied to every word, so a future standard word starting with "ات" fails the test until it is added to `STANDARD_WORDS`. Fix: acceptable as is; consider a per-line `# noqa: arabic` escape hatch so a legitimate hit does not force a global allowlist entry.

4. **[nit]** app/services/robot_registry.py (and other files) — user text still contains the mixed-register form "الـ process", "الـ Agent", "الـ LLM". These are valid MSA-with-loanword usage, so this is not a defect. Fix: none needed.

5. **[nit]** tests/test_cases.py:`test_new_version_deactivates_the_old_one` — the test now derives the bumped version from `BALADY_RENEWAL.version + 1`, which is the right way to make it independent of the template's version. Fix: none needed. It is an improvement over the old hard-coded `2`.

### Notes
- The template version bump from 1 to 2 (`BALADY_RENEWAL`) is needed because `ensure_template` raises `TemplateMismatchError` when steps change without a new version. `docs/DECISIONS.md` records this decision, and `tests/test_cases.py` covers the new version. DESIGN.md's step-8 text is updated to match.
- The plain-text email is now rendered with a separate non-escaping Jinja environment, and the regression test asserts the `&action=complete` link and the unescaped body. This is the right trade-off, since the plain-text part is never parsed as HTML. The HTML part stays autoescaped and the test still checks it.
- `DESIGN.md` is not fully MSA: the diff changes only step 8, while the rest of the document (for example "5 دقايق", "لو فيه") is colloquial. This is documentation, not user-facing output.
- I did not run the test suite. I read the diff only, so I cannot confirm that `tests/test_arabic_copy.py` passes against the remaining literals in files the diff does not touch (for example `app/services/notify.py`, `workflows/`, and `api/schemas*.py`).
- The review was done from the diff alone. I did not open `AGENTS.md` or `docs/REVIEW_CHECKLIST.md` beyond the part shown in the diff.
