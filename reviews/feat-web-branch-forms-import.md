# Review: feat/web-branch-forms-import

**Reviewed by:** round 1: opencode (opencode/deepseek-v4.1-flash-free); round 2: gemini (gemini/gemini-3.8-flash)  
**Checklist:** docs/REVIEW_CHECKLIST.md

## Round 1

_Reviewer: opencode (opencode/deepseek-v4.1-flash-free) - origin/main...6d6047d38f7a on 2026-12-16 17:26._

### Verdict
`changes requested`

### Findings
1. **[major]** docs/features/README.md:25 — rule 10.2: the index now has two rows for the same file; the old one, *"Branches (create, edit, deactivate) and the master sheet import | web: not built yet | 2026-12-15"*, directly contradicts this diff (which builds those dialogs and the import screen) and the updated row two lines above it. Fix: delete the stale row.

2. **[major]** docs/features/branches.md:158 — rule 10.2 (wrong error status in a handoff file): "the server decides: another region is 403, a taken code 409". Only creating a branch in, or moving it to, another region is 403 (`app/services/branches.py:64-66` `_may_place`); editing or deactivating a branch outside the caller's scope is 404 «هذا الفرع غير موجود» (`app/services/branches.py:102-109` `in_scope`). Fix: say 403 for create / move-to-region and 404 for a branch outside the scope.

3. **[minor]** web/src/app/branches/import/master-rows.tsx:28 (and :84) — rule 7.2: the preview prints raw API keys to the user. `row.branch_changes` is `sorted(wanted)` of `name`, `city`, `municipality`, `region_id`, `attributes` (`app/services/branch_import.py:31-45,87`), so the Arabic screen reads «الحقول التي تتغيّر: attributes، city، name»; line 84 likewise prints `region_code` (English code, e.g. "الرياض · central" in `10-master-import-preview.png`). Fix: map the change keys through the existing Arabic labels (`branches.form.name/city/municipality/region` plus a label for `attributes`), and drop or localise `region_code`.

4. **[minor]** docs/features/branches.md:243-245 — rule 10.2: the browser check says "a taken code shows the server's 409 message (`08`)" and "shows a 409 for a running case (`09`)", but the same paragraph says every write was answered by a Playwright route, and the texts in the screenshots are not the API's: «رمز الفرع مستخدم من قبل.» vs `branches.create` «كود الفرع مستخدم لفرع آخر» (`app/services/branches.py:90`), and «لا يمكن تعطيل فرع له حالة جارية.» vs `apply_changes` «للفرع N حالة تجديد مفتوحة؛ أغلقها قبل إيقاف الفرع» (`branches.py:141`). The evidence therefore does not show the real server refusals. Fix: either reword to say the 409 bodies were mocked (with the API's own wording in the mock), or run the check against the real API.

5. **[nit]** web/src/app/branches/import/master-preview.tsx:59 — `key={notice}` collides if the API ever returns the same notice twice. Fix: key by index (`key={`${index}-${notice}`}`), as `master-rows.tsx:16` does.

6. **[nit]** web/src/lib/page-permissions.ts:24 — rule 8.1: the new `/branches/import` → `imports:create` guard is not pinned by any test (`page-permissions.test.ts` has no case for it and §6 of the handoff lists none); only the browser check covers it. Fix: add one `expect(pagePermission("/branches/import")).toBe("imports:create")` (and a `canOpenPage` refusal) to `page-permissions.test.ts`.

### Notes
- The code itself reads correctly against the contract: `POST/PATCH /branches`, `GET/POST /imports/master*` exist in `zod.gen.ts`/`app/services/branches.py`/`app/services/master_import.py` with the codes the forms expect (`branch_code_taken` 409, `branch_has_running_cases` 409, `import_changed` 409, `import_expired` 410), and `api-contract.ts` route matching does not collide (`/imports/master/template` vs `/imports/{import_id}`).
- Hiding «إضافة فرع / تعديل / تعطيل / استيراد» is display only; `api/branches.py` guards every write with `require("branches", "manage")` / `require("imports", "create")` — consistent with rule 2/§3.4.
- The three new PNGs were opened: invented demo data only (no customer, real license or secret) — rule 9.3 is fine.
- File and function/component sizes are inside the limits; `master-import.tsx` / `master-preview.tsx` / `use-master-import.ts` are near copies of `web/src/app/assets/import/*` — sharing would be cheaper to maintain, but no checklist rule requires it.
- The PR's "MCP verification" and "Security review (Claude, extra layer)" sections are not part of the diff, so I could not check §9.1 or §10.3. Also note `GET /imports/master/{import_id}` exists (re-read a preview) and is unused by the screens; confirm that is intended.

## Round 2

_Reviewer: gemini (gemini/gemini-3.8-flash) - origin/main...ebdcfc0a051f on 2026-12-17 11:22._

### Verdict
`approve`

### Findings
None.

### Notes
- The dialog validation, contract enforcement, and clean error unwrapping for Pydantic validator messages (without the English prefix) provide an excellent Arabic UX.
- The master sheet import workflow (`upload` → `preview` → `commit`) cleanly handles `409 import_changed` and `410 import_expired` by resetting to preview/re-upload while keeping other errors in place.
- All code and test files adhere strictly to file size and function line limits (<300 lines per file, <60 lines per component/function).
